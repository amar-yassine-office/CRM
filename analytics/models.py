# Create your models here.
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class KPIDefinition(TimeStampedModel):
    class Domain(models.TextChoices):
        PIPELINE = "pipeline", _("Sales & Pipeline")
        CATALOG = "catalog", _("Products & Catalog")
        WARRANTY = "warranty", _("Devices & Warranty")
        SUPPORT_RMA = "support_rma", _("Support & RMA")
        MARKETING = "marketing", _("Marketing & Launches")
        ACCOUNTANTS = "accountants", _("Accounting & Finance")

    class AggregationType(models.TextChoices):
        SUM = "sum", _("Sum")
        COUNT = "count", _("Count")
        AVG = "avg", _("Average")
        RATIO = "ratio", _("Ratio / Percentage")

    name = models.CharField(max_length=180, unique=True, db_index=True)
    code = models.CharField(max_length=50, unique=True, db_index=True)
    domain = models.CharField(
        max_length=24,
        choices=Domain.choices,
        default=Domain.PIPELINE,
        db_index=True,
    )
    aggregation_type = models.CharField(
        max_length=16,
        choices=AggregationType.choices,
        default=AggregationType.COUNT,
    )
    unit = models.CharField(
        max_length=24,
        default="units",
        help_text=_("e.g., USD, units, claims, %, days"),
    )
    target_value = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
    )
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["domain", "name"]
        verbose_name = _("KPI Definition")
        verbose_name_plural = _("KPI Definitions")

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class AnalyticsSnapshot(TimeStampedModel):
    class Granularity(models.TextChoices):
        DAILY = "daily", _("Daily")
        WEEKLY = "weekly", _("Weekly")
        MONTHLY = "monthly", _("Monthly")

    kpi = models.ForeignKey(
        KPIDefinition,
        on_delete=models.CASCADE,
        related_name="snapshots",
    )
    granularity = models.CharField(
        max_length=16,
        choices=Granularity.choices,
        default=Granularity.DAILY,
        db_index=True,
    )
    period_start = models.DateField(db_index=True)
    period_end = models.DateField(db_index=True)
    dimension_key = models.CharField(
        max_length=100,
        default="GLOBAL",
        db_index=True,
        help_text=_(
            "Optional segment/region/model filter key (e.g., GLOBAL, MENA, 5G)."
        ),
    )
    value = models.DecimalField(
        max_digits=16,
        decimal_places=4,
        default=Decimal("0.0000"),
    )
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-period_start", "kpi__code"]
        verbose_name = _("Analytics Snapshot")
        verbose_name_plural = _("Analytics Snapshots")
        indexes = [
            models.Index(fields=["kpi", "granularity", "period_start"]),
            models.Index(fields=["granularity", "period_start"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["kpi", "granularity", "period_start", "dimension_key"],
                name="unique_kpi_snapshot_period_dimension",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kpi.code} [{self.granularity}] {self.period_start}: {self.value}"


class AnalyticsAlertRule(TimeStampedModel):
    class Condition(models.TextChoices):
        GT = "gt", _("Greater Than (>)")
        GTE = "gte", _("Greater Than or Equal (>=)")
        LT = "lt", _("Less Than (<)")
        LTE = "lte", _("Less Than or Equal (<=)")

    class Severity(models.TextChoices):
        INFO = "info", _("Info")
        WARNING = "warning", _("Warning")
        CRITICAL = "critical", _("Critical")

    name = models.CharField(max_length=180, db_index=True)
    kpi = models.ForeignKey(
        KPIDefinition,
        on_delete=models.CASCADE,
        related_name="alert_rules",
    )
    condition = models.CharField(
        max_length=8,
        choices=Condition.choices,
        default=Condition.GT,
    )
    threshold_value = models.DecimalField(max_digits=16, decimal_places=4)
    severity = models.CharField(
        max_length=16,
        choices=Severity.choices,
        default=Severity.WARNING,
        db_index=True,
    )
    notify_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="analytics_alert_rules",
    )
    last_triggered_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["severity", "name"]
        verbose_name = _("Analytics Alert Rule")
        verbose_name_plural = _("Analytics Alert Rules")

    def __str__(self) -> str:
        return f"{self.name} ({self.kpi.code} {self.condition} {self.threshold_value})"


class ReportExportJob(TimeStampedModel):
    class ExportFormat(models.TextChoices):
        CSV = "csv", _("CSV")
        XLSX = "xlsx", _("Excel (XLSX)")
        JSON = "json", _("JSON")
        PDF = "pdf", _("PDF")

    class JobStatus(models.TextChoices):
        PENDING = "pending", _("Pending")
        PROCESSING = "processing", _("Processing")
        COMPLETED = "completed", _("Completed")
        FAILED = "failed", _("Failed")

    job_code = models.CharField(max_length=48, unique=True, db_index=True)
    domain = models.CharField(
        max_length=24,
        choices=KPIDefinition.Domain.choices,
        default=KPIDefinition.Domain.PIPELINE,
        db_index=True,
    )
    export_format = models.CharField(
        max_length=12,
        choices=ExportFormat.choices,
        default=ExportFormat.CSV,
    )
    status = models.CharField(
        max_length=16,
        choices=JobStatus.choices,
        default=JobStatus.PENDING,
        db_index=True,
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="analytics_export_jobs",
    )
    date_from = models.DateField(null=True, blank=True)
    date_to = models.DateField(null=True, blank=True)
    filters = models.JSONField(default=dict, blank=True)
    row_count = models.PositiveIntegerField(
        default=0,
        validators=[MinValueValidator(0)],
    )
    file_path = models.CharField(max_length=500, blank=True)
    error_message = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Report Export Job")
        verbose_name_plural = _("Report Export Jobs")

    def __str__(self) -> str:
        return f"{self.job_code} [{self.domain}/{self.export_format}] ({self.status})"
