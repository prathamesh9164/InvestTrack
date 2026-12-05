from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction as db_transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from assets.models import Asset
from .models import Transaction, TransactionAudit


@dataclass(frozen=True)
class LedgerEntry:
    """Lightweight representation used for chronological holdings validation."""

    tx_id: UUID | None
    transaction_date: date
    transaction_type: str
    quantity: Decimal
    created_at: datetime | None


def serialize_transaction_snapshot(tx: Transaction) -> dict[str, Any]:
    """Convert a Transaction instance into a JSON-serializable audit snapshot."""
    return {
        "id": str(tx.id),
        "asset_id": str(tx.asset_id),
        "asset_symbol": tx.asset.symbol,
        "asset_name": tx.asset.name,
        "transaction_type": tx.transaction_type,
        "transaction_date": tx.transaction_date.isoformat(),
        "quantity": str(tx.quantity),
        "unit_price": str(tx.unit_price),
        "brokerage": str(tx.brokerage),
        "taxes": str(tx.taxes),
        "other_charges": str(tx.other_charges),
        "currency": tx.currency,
        "exchange_rate_to_inr": str(tx.exchange_rate_to_inr),
        "notes": tx.notes,
        "source": tx.source,
        "import_batch_id": str(tx.import_batch_id) if tx.import_batch_id else None,
        "is_deleted": tx.is_deleted,
        "deleted_at": tx.deleted_at.isoformat() if tx.deleted_at else None,
    }


def validate_transaction_fields(
    *,
    asset: Asset,
    transaction_type: str,
    transaction_date: date,
    quantity: Decimal,
    unit_price: Decimal,
    brokerage: Decimal,
    taxes: Decimal,
    other_charges: Decimal,
    currency: str,
    exchange_rate_to_inr: Decimal,
) -> None:
    """Enforce scalar business rules before chronological ledger checks."""
    errors: dict[str, str] = {}

    if not asset.is_active:
        errors["asset"] = "Selected asset is inactive."

    if transaction_type not in (Transaction.TransactionType.BUY, Transaction.TransactionType.SELL):
        errors["transaction_type"] = "Transaction type must be BUY or SELL."

    if not isinstance(transaction_date, date):
        errors["transaction_date"] = "Transaction date must be a valid date."

    if quantity <= Decimal("0"):
        errors["quantity"] = "Quantity must be greater than zero."

    if unit_price <= Decimal("0"):
        errors["unit_price"] = "Unit price must be greater than zero."

    if brokerage < Decimal("0"):
        errors["brokerage"] = "Brokerage cannot be negative."

    if taxes < Decimal("0"):
        errors["taxes"] = "Taxes cannot be negative."

    if other_charges < Decimal("0"):
        errors["other_charges"] = "Other charges cannot be negative."

    if currency != asset.currency:
        errors["currency"] = (
            f"Currency ({currency}) must match the asset's configured currency ({asset.currency})."
        )

    if exchange_rate_to_inr <= Decimal("0"):
        errors["exchange_rate_to_inr"] = "Exchange rate to INR must be positive."

    if errors:
        raise ValidationError(errors)


def validate_chronological_sequence(entries: list[LedgerEntry]) -> None:
    """
    Walk transactions chronologically (BUY before SELL on the same date)
    and ensure holdings never go negative at any point in time.
    """
    ordered = sorted(
        entries,
        key=lambda item: (
            item.transaction_date,
            0 if item.transaction_type == Transaction.TransactionType.BUY else 1,
            item.created_at or timezone.now(),
            str(item.tx_id or ""),
        ),
    )

    running_qty = Decimal("0")
    for entry in ordered:
        if entry.transaction_type == Transaction.TransactionType.BUY:
            running_qty += entry.quantity
        else:
            if entry.quantity > running_qty:
                raise ValidationError(
                    {
                        "quantity": (
                            f"Insufficient holdings on {entry.transaction_date.isoformat()}: "
                            f"available {running_qty.normalize()}, attempted to sell {entry.quantity.normalize()}."
                        )
                    }
                )
            running_qty -= entry.quantity


def _load_asset_ledger_entries(asset: Asset, exclude_tx_id: UUID | None = None) -> list[LedgerEntry]:
    qs = Transaction.objects.filter(asset=asset, is_deleted=False).order_by(
        "transaction_date", "created_at", "id"
    )
    if exclude_tx_id is not None:
        qs = qs.exclude(pk=exclude_tx_id)
    return [
        LedgerEntry(
            tx_id=row.id,
            transaction_date=row.transaction_date,
            transaction_type=row.transaction_type,
            quantity=row.quantity,
            created_at=row.created_at,
        )
        for row in qs
    ]


@db_transaction.atomic
def create_transaction(validated_data: dict[str, Any]) -> Transaction:
    """Validate chronologically, create a Transaction, and record CREATE audit."""
    asset: Asset = Asset.objects.select_for_update().get(pk=validated_data["asset"].pk)
    tx_data = {
        "asset": asset,
        "transaction_type": validated_data["transaction_type"],
        "transaction_date": validated_data["transaction_date"],
        "quantity": validated_data["quantity"],
        "unit_price": validated_data["unit_price"],
        "brokerage": validated_data.get("brokerage", Decimal("0.0000")),
        "taxes": validated_data.get("taxes", Decimal("0.0000")),
        "other_charges": validated_data.get("other_charges", Decimal("0.0000")),
        "currency": validated_data.get("currency", asset.currency),
        "exchange_rate_to_inr": validated_data.get("exchange_rate_to_inr", Decimal("1.000000")),
        "notes": validated_data.get("notes", ""),
        "external_reference": (validated_data.get("external_reference") or "").strip()[:100],
        "source": validated_data.get("source", Transaction.Source.MANUAL),
        "import_batch": validated_data.get("import_batch"),
    }

    validate_transaction_fields(
        asset=tx_data["asset"],
        transaction_type=tx_data["transaction_type"],
        transaction_date=tx_data["transaction_date"],
        quantity=tx_data["quantity"],
        unit_price=tx_data["unit_price"],
        brokerage=tx_data["brokerage"],
        taxes=tx_data["taxes"],
        other_charges=tx_data["other_charges"],
        currency=tx_data["currency"],
        exchange_rate_to_inr=tx_data["exchange_rate_to_inr"],
    )

    entries = _load_asset_ledger_entries(asset)
    entries.append(
        LedgerEntry(
            tx_id=None,
            transaction_date=tx_data["transaction_date"],
            transaction_type=tx_data["transaction_type"],
            quantity=tx_data["quantity"],
            created_at=timezone.now(),
        )
    )
    validate_chronological_sequence(entries)

    tx = Transaction.objects.create(**tx_data)
    TransactionAudit.objects.create(
        transaction=tx,
        action=TransactionAudit.Action.CREATE,
        old_values=None,
        new_values=serialize_transaction_snapshot(tx),
    )
    return tx


@db_transaction.atomic
def update_transaction(instance: Transaction, validated_data: dict[str, Any]) -> Transaction:
    """Validate chronologically across affected assets, update Transaction, and log UPDATE audit."""
    locked_tx = Transaction.objects.select_for_update().select_related("asset").get(pk=instance.pk)
    if locked_tx.is_deleted:
        raise ValidationError({"detail": "Cannot edit a deleted transaction."})

    old_snapshot = serialize_transaction_snapshot(locked_tx)
    old_asset = locked_tx.asset
    new_asset: Asset = validated_data.get("asset", old_asset)

    # Lock assets in deterministic order to avoid deadlocks if asset changed
    asset_ids = sorted({old_asset.pk, new_asset.pk}, key=str)
    for aid in asset_ids:
        Asset.objects.select_for_update().get(pk=aid)

    updated_fields = {
        "asset": new_asset,
        "transaction_type": validated_data.get("transaction_type", locked_tx.transaction_type),
        "transaction_date": validated_data.get("transaction_date", locked_tx.transaction_date),
        "quantity": validated_data.get("quantity", locked_tx.quantity),
        "unit_price": validated_data.get("unit_price", locked_tx.unit_price),
        "brokerage": validated_data.get("brokerage", locked_tx.brokerage),
        "taxes": validated_data.get("taxes", locked_tx.taxes),
        "other_charges": validated_data.get("other_charges", locked_tx.other_charges),
        "currency": validated_data.get("currency", locked_tx.currency),
        "exchange_rate_to_inr": validated_data.get(
            "exchange_rate_to_inr", locked_tx.exchange_rate_to_inr
        ),
        "notes": validated_data.get("notes", locked_tx.notes),
    }

    validate_transaction_fields(
        asset=updated_fields["asset"],
        transaction_type=updated_fields["transaction_type"],
        transaction_date=updated_fields["transaction_date"],
        quantity=updated_fields["quantity"],
        unit_price=updated_fields["unit_price"],
        brokerage=updated_fields["brokerage"],
        taxes=updated_fields["taxes"],
        other_charges=updated_fields["other_charges"],
        currency=updated_fields["currency"],
        exchange_rate_to_inr=updated_fields["exchange_rate_to_inr"],
    )

    if old_asset.pk != new_asset.pk:
        old_asset_entries = _load_asset_ledger_entries(old_asset, exclude_tx_id=locked_tx.id)
        validate_chronological_sequence(old_asset_entries)

    new_asset_entries = _load_asset_ledger_entries(new_asset, exclude_tx_id=locked_tx.id)
    new_asset_entries.append(
        LedgerEntry(
            tx_id=locked_tx.id,
            transaction_date=updated_fields["transaction_date"],
            transaction_type=updated_fields["transaction_type"],
            quantity=updated_fields["quantity"],
            created_at=locked_tx.created_at,
        )
    )
    validate_chronological_sequence(new_asset_entries)

    for field_name, field_value in updated_fields.items():
        setattr(locked_tx, field_name, field_value)
    try:
        locked_tx.full_clean()
    except DjangoValidationError as exc:
        raise ValidationError(exc.message_dict)
    locked_tx.save()

    TransactionAudit.objects.create(
        transaction=locked_tx,
        action=TransactionAudit.Action.UPDATE,
        old_values=old_snapshot,
        new_values=serialize_transaction_snapshot(locked_tx),
    )
    return locked_tx


@db_transaction.atomic
def soft_delete_transaction(instance: Transaction) -> Transaction:
    """
    Soft-delete a transaction after verifying remaining chronological sequence
    does not leave any subsequent SELL with insufficient holdings.
    """
    locked_tx = Transaction.objects.select_for_update().select_related("asset").get(pk=instance.pk)
    if locked_tx.is_deleted:
        raise ValidationError({"detail": "Transaction is already deleted."})

    Asset.objects.select_for_update().get(pk=locked_tx.asset_id)
    remaining_entries = _load_asset_ledger_entries(locked_tx.asset, exclude_tx_id=locked_tx.id)
    validate_chronological_sequence(remaining_entries)

    old_snapshot = serialize_transaction_snapshot(locked_tx)
    locked_tx.is_deleted = True
    locked_tx.deleted_at = timezone.now()
    locked_tx.save(update_fields=["is_deleted", "deleted_at", "updated_at"])

    TransactionAudit.objects.create(
        transaction=locked_tx,
        action=TransactionAudit.Action.DELETE,
        old_values=old_snapshot,
        new_values=serialize_transaction_snapshot(locked_tx),
    )
    return locked_tx
