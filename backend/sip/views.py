from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from mutual_funds.models import MutualFundScheme
from .models import SIPInstallment, SIPPlan
from .reconciliation_service import (
    confirm_historical_reconciliation,
    preview_historical_reconciliation,
)
from .serializers import (
    ExecuteInstallmentSerializer,
    ExtendScheduleSerializer,
    InstallmentNoteSerializer,
    ReconcileConfirmSerializer,
    SIPInstallmentSerializer,
    SIPPlanCreateSerializer,
    SIPPlanSerializer,
    SIPPlanUpdateSerializer,
)
from .services import (
    cancel_sip_plan,
    create_sip_plan,
    execute_installment,
    extend_sip_schedule,
    fail_installment,
    generate_installments_for_plan,
    pause_sip_plan,
    resume_sip_plan,
    skip_installment,
)


class SIPPlanListCreateView(APIView):
    """GET /api/sips/ & POST /api/sips/"""

    def get(self, request):
        plans = SIPPlan.objects.select_related("asset__mutual_fund_scheme").prefetch_related(
            "installments"
        )
        status_filter = request.query_params.get("status", "").strip().upper()
        if status_filter:
            plans = plans.filter(status=status_filter)
        return Response(
            {"results": SIPPlanSerializer(plans, many=True).data},
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        serializer = SIPPlanCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        scheme = get_object_or_404(
            MutualFundScheme.objects.select_related("asset"),
            pk=data["scheme_id"],
        )
        plan = create_sip_plan(
            scheme=scheme,
            name=data.get("name", ""),
            monthly_amount=data["monthly_amount"],
            start_date=data["start_date"],
            end_date=data.get("end_date"),
            installment_day=data["installment_day"],
            total_planned_installments=data.get("total_planned_installments"),
            horizon_months=data.get("horizon_months", 12),
        )
        return Response(SIPPlanSerializer(plan).data, status=status.HTTP_201_CREATED)


class SIPPlanDetailView(APIView):
    """GET / PATCH /api/sips/{id}/"""

    def get(self, request, pk):
        plan = get_object_or_404(
            SIPPlan.objects.select_related("asset__mutual_fund_scheme").prefetch_related(
                "installments"
            ),
            pk=pk,
        )
        return Response(SIPPlanSerializer(plan).data, status=status.HTTP_200_OK)

    def patch(self, request, pk):
        plan = get_object_or_404(SIPPlan, pk=pk)
        serializer = SIPPlanUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if "monthly_amount" in data and data["monthly_amount"] <= 0:
            raise ValidationError({"monthly_amount": "Amount must be greater than zero."})
        if "end_date" in data and data["end_date"] is not None and data["end_date"] < plan.start_date:
            raise ValidationError({"end_date": "End date cannot be earlier than start date."})

        for field, val in data.items():
            setattr(plan, field, val)
        plan.save()
        return Response(SIPPlanSerializer(plan).data, status=status.HTTP_200_OK)


class SIPPlanPauseView(APIView):
    """POST /api/sips/{id}/pause/"""

    def post(self, request, pk):
        plan = get_object_or_404(SIPPlan, pk=pk)
        updated = pause_sip_plan(plan)
        return Response(SIPPlanSerializer(updated).data, status=status.HTTP_200_OK)


class SIPPlanResumeView(APIView):
    """POST /api/sips/{id}/resume/"""

    def post(self, request, pk):
        plan = get_object_or_404(SIPPlan, pk=pk)
        updated = resume_sip_plan(plan)
        return Response(SIPPlanSerializer(updated).data, status=status.HTTP_200_OK)


class SIPPlanCancelView(APIView):
    """POST /api/sips/{id}/cancel/"""

    def post(self, request, pk):
        plan = get_object_or_404(SIPPlan, pk=pk)
        updated = cancel_sip_plan(plan)
        return Response(SIPPlanSerializer(updated).data, status=status.HTTP_200_OK)


class SIPPlanGenerateInstallmentsView(APIView):
    """POST /api/sips/{id}/generate-installments/"""

    def post(self, request, pk):
        plan = get_object_or_404(SIPPlan, pk=pk)
        payload = dict(request.data)
        if "additional_months" not in payload and "horizon_months" in payload:
            payload["additional_months"] = payload["horizon_months"]
        serializer = ExtendScheduleSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        result = extend_sip_schedule(
            plan,
            additional_months=serializer.validated_data["additional_months"],
            new_end_date=serializer.validated_data.get("new_end_date"),
        )
        return Response(
            {
                "generated_count": result["generated_count"],
                "generated_dates": result["generated_dates"],
                "installments": SIPInstallmentSerializer(result["installments"], many=True).data,
                "last_installment_date": result["last_installment_date"],
                "end_date": result["end_date"],
                "next_installment_date": result["next_installment_date"],
                "total_installments": result["total_installments"],
                "restriction_reason": result["restriction_reason"],
            },
            status=status.HTTP_200_OK,
        )


class SIPInstallmentsListView(APIView):
    """GET /api/sips/{id}/installments/"""

    def get(self, request, pk):
        plan = get_object_or_404(SIPPlan, pk=pk)
        installments = plan.installments.order_by("due_date")
        return Response(
            {"results": SIPInstallmentSerializer(installments, many=True).data},
            status=status.HTTP_200_OK,
        )


class SIPInstallmentExecuteView(APIView):
    """POST /api/sips/installments/{id}/execute/"""

    def post(self, request, pk):
        installment = get_object_or_404(SIPInstallment, pk=pk)
        serializer = ExecuteInstallmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = execute_installment(installment, **serializer.validated_data)
        return Response(SIPInstallmentSerializer(updated).data, status=status.HTTP_200_OK)


class SIPInstallmentSkipView(APIView):
    """POST /api/sips/installments/{id}/skip/"""

    def post(self, request, pk):
        installment = get_object_or_404(SIPInstallment, pk=pk)
        serializer = InstallmentNoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = skip_installment(installment, notes=serializer.validated_data.get("notes", ""))
        return Response(SIPInstallmentSerializer(updated).data, status=status.HTTP_200_OK)


class SIPInstallmentFailView(APIView):
    """POST /api/sips/installments/{id}/fail/"""

    def post(self, request, pk):
        installment = get_object_or_404(SIPInstallment, pk=pk)
        serializer = InstallmentNoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = fail_installment(installment, notes=serializer.validated_data.get("notes", ""))
        return Response(SIPInstallmentSerializer(updated).data, status=status.HTTP_200_OK)


class SIPReconcilePreviewView(APIView):
    """GET /api/sips/{id}/reconcile/preview/?fetch_nav=true|false"""

    def get(self, request, pk):
        plan = get_object_or_404(SIPPlan.objects.select_related("asset"), pk=pk)
        fetch_nav = request.query_params.get("fetch_nav", "true").lower() not in (
            "false",
            "0",
            "no",
        )
        data = preview_historical_reconciliation(plan, fetch_remote_nav=fetch_nav)
        return Response(data, status=status.HTTP_200_OK)


class SIPReconcileConfirmView(APIView):
    """POST /api/sips/{id}/reconcile/confirm/"""

    def post(self, request, pk):
        plan = get_object_or_404(SIPPlan.objects.select_related("asset"), pk=pk)
        serializer = ReconcileConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = confirm_historical_reconciliation(plan, serializer.validated_data["items"])
        return Response(result, status=status.HTTP_200_OK)
