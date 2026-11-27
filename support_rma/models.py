# Create your models here.
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from devices_warranty.models import DeviceUnit


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SupportTicket(TimeStampedModel):
    class TicketStatus(models.TextChoices):
        OPEN = "open", _("Open")
        IN_PROGRESS = "in_progress", _("In Progress")
        WAITING_CUSTOMER = "waiting_customer", _("Waiting for Customer / Partner")
        ESCALATED = "escalated", _("Escalated")
        RESOLVED = "resolved", _("Resolved")
        CLOSED = "closed", _("Closed")

    class Priority(models.TextChoices):
        LOW = "low", _("Low")
        MEDIUM = "medium", _("Medium")
        HIGH = "high", _("High")
        URGENT = "urgent", _("Urgent")

    class Channel(models.TextChoices):
        PORTAL = "portal", _("Partner / Customer Portal")
        EMAIL = "email", _("Email")
        PHONE = "phone", _("Phone / Hotline")
        CHAT = "chat", _("Live Chat / Messaging")

    ticket_number = models.CharField(max_length=40, unique=True, db_index=True)
    subject = models.CharField(max_length=255, db_index=True)
    description = models.TextField()

    device = models.ForeignKey(
        DeviceUnit,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="support_tickets",
    )

    # Optional cross-app links (Account / Contact / User)
    account_id_ref = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        db_index=True,
    )
    contact_id_ref = models.PositiveBigIntegerField(
        null=True,
        blank=True,
    )
    assigned_agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_support_tickets",
    )

    status = models.CharField(
        max_length=24,
        choices=TicketStatus.choices,
        default=TicketStatus.OPEN,
        db_index=True,
    )
    priority = models.CharField(
        max_length=16,
        choices=Priority.choices,
        default=Priority.MEDIUM,
        db_index=True,
    )
    channel = models.CharField(
        max_length=20,
        choices=Channel.choices,
        default=Channel.PORTAL,
    )

    sla_due_at = models.DateTimeField(null=True, blank=True, db_index=True)
    is_sla_breached = models.BooleanField(default=False, db_index=True)
    first_responded_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Support Ticket")
        verbose_name_plural = _("Support Tickets")
        indexes = [
            models.Index(fields=["status", "priority"]),
            models.Index(fields=["assigned_agent", "status"]),
            models.Index(fields=["status", "is_sla_breached"]),
        ]

    def __str__(self) -> str:
        return f"{self.ticket_number} — {self.subject}"


class RMARequest(TimeStampedModel):
    class RMAStatus(models.TextChoices):
        REQUESTED = "requested", _("Requested")
        AUTHORIZED = "authorized", _("RMA Authorized")
        IN_TRANSIT_BACK = "in_transit_back", _("Device In Transit to Hub")
        RECEIVED = "received", _("Received & Under Inspection")
        APPROVED_DISPOSITION = "approved_disposition", _("Disposition Approved")
        COMPLETED = "completed", _("Completed")
        REJECTED = "rejected", _("Rejected")
        CANCELLED = "cancelled", _("Cancelled")

    class DispositionType(models.TextChoices):
        REPLACE_UNIT = "replace_unit", _("Replacement Unit")
        REPAIR_RETURN = "repair_return", _("Repair & Return")
        CREDIT_NOTE = "credit_note", _("Credit Note / Refund")
        DOA_SWAP = "doa_swap", _("DOA (Dead on Arrival) Swap")

    rma_number = models.CharField(max_length=40, unique=True, db_index=True)
    ticket = models.ForeignKey(
        SupportTicket,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rma_requests",
    )
    device = models.ForeignKey(
        DeviceUnit,
        on_delete=models.PROTECT,
        related_name="rma_requests",
    )

    # Optional cross-app reference to linked warranty claim
    warranty_claim_id_ref = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        db_index=True,
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_rma_requests",
    )

    status = models.CharField(
        max_length=28,
        choices=RMAStatus.choices,
        default=RMAStatus.REQUESTED,
        db_index=True,
    )
    disposition = models.CharField(
        max_length=24,
        choices=DispositionType.choices,
        default=DispositionType.REPAIR_RETURN,
        db_index=True,
    )

    reason_summary = models.CharField(max_length=255)
    inspection_notes = models.TextField(blank=True)
    credit_or_fee_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=3, default="USD")

    authorized_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("RMA Request")
        verbose_name_plural = _("RMA Requests")
        indexes = [
            models.Index(fields=["status", "disposition"]),
            models.Index(fields=["device", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.rma_number} ({self.device.imei_1}) [{self.status}]"


class RMAShipment(TimeStampedModel):
    class Direction(models.TextChoices):
        INBOUND = "inbound", _("Inbound (Customer / Partner -> Hub)")
        OUTBOUND = "outbound", _("Outbound (Hub -> Customer / Partner)")

    class ShipmentStatus(models.TextChoices):
        LABEL_CREATED = "label_created", _("Label Created")
        IN_TRANSIT = "in_transit", _("In Transit")
        DELIVERED = "delivered", _("Delivered")
        FAILED = "failed", _("Delivery Failed / Returned")

    rma_request = models.ForeignKey(
        RMARequest,
        on_delete=models.CASCADE,
        related_name="shipments",
    )
    direction = models.CharField(
        max_length=16,
        choices=Direction.choices,
        default=Direction.INBOUND,
        db_index=True,
    )
    carrier_name = models.CharField(max_length=120, db_index=True)
    tracking_number = models.CharField(max_length=120, unique=True, db_index=True)
    status = models.CharField(
        max_length=20,
        choices=ShipmentStatus.choices,
        default=ShipmentStatus.LABEL_CREATED,
        db_index=True,
    )
    shipping_cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    shipped_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("RMA Shipment")
        verbose_name_plural = _("RMA Shipments")

    def __str__(self) -> str:
        return (
            f"{self.rma_request.rma_number} | {self.direction} | {self.tracking_number}"
        )


class TicketComment(TimeStampedModel):
    ticket = models.ForeignKey(
        SupportTicket,
        on_delete=models.CASCADE,
        related_name="comments",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="support_ticket_comments",
    )
    body = models.TextField()
    is_internal = models.BooleanField(
        default=False,
        db_index=True,
        help_text=_("Internal team note hidden from external partner/customer."),
    )

    class Meta:
        ordering = ["created_at"]
        verbose_name = _("Ticket Comment")
        verbose_name_plural = _("Ticket Comments")

    def __str__(self) -> str:
        visibility = "Internal" if self.is_internal else "Public"
        return f"Comment #{self.pk} on {self.ticket.ticket_number} ({visibility})"
