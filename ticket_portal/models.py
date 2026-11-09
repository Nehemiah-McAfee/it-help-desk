from django.db import models
from django.contrib.auth.models import User

class Ticket(models.Model):
    class Type(models.TextChoices):
        HARDWARE = "hardware", "Hardware"
        SOFTWARE = "software", "Software"
        NETWORK = "network", "Network"
        ACCOUNT_ACCESS = "account_access", "Account access"
        OTHER = "other", "Other"

    subject = models.CharField(max_length=250)
    description = models.TextField()
    is_open = models.BooleanField(default=True)
    ticket_type = models.CharField(
        max_length=20,
        choices=Type.choices,
        default=Type.OTHER,
    )

    created_by = models.ForeignKey(User,on_delete=models.CASCADE)

    created_at = models.DateTimeField(auto_now_add=True)



class TicketReply(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="replies")
    message = models.TextField()

    created_by = models.ForeignKey(User,on_delete=models.CASCADE)

    created_at = models.DateTimeField(auto_now_add=True)