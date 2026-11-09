from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .ai import (
    SuggestionError,
    classify_ticket_category,
    generate_ticket_suggestion,
)
from .models import Ticket, TicketReply


class TicketAccessTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="customer", password="pass")
        self.other_user = User.objects.create_user(username="other", password="pass")
        self.staff = User.objects.create_user(
            username="staff",
            password="pass",
            is_staff=True,
        )
        self.user_ticket = Ticket.objects.create(
            subject="My issue",
            description="Details",
            created_by=self.user,
        )
        self.other_ticket = Ticket.objects.create(
            subject="Another issue",
            description="Details",
            created_by=self.other_user,
        )

    def test_my_tickets_only_shows_current_users_tickets(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("my_tickets"))

        self.assertContains(response, self.user_ticket.subject)
        self.assertNotContains(response, self.other_ticket.subject)

    def test_ticket_creator_can_view_ticket(self):
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("ticket_view", args=[self.user_ticket.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.user_ticket.subject)

    def test_user_cannot_view_another_users_ticket(self):
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("ticket_view", args=[self.other_ticket.pk]),
        )

        self.assertEqual(response.status_code, 404)

    def test_staff_can_view_any_ticket_and_staff_queue(self):
        self.client.force_login(self.staff)

        detail_response = self.client.get(
            reverse("ticket_view", args=[self.other_ticket.pk]),
        )
        list_response = self.client.get(reverse("ticket_list"))

        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, self.other_ticket.subject)
        self.assertContains(list_response, self.user_ticket.subject)
        self.assertContains(list_response, self.other_ticket.subject)
        self.assertNotContains(list_response, "Submit Issue")

    def test_staff_can_categorize_ticket(self):
        self.client.force_login(self.staff)

        response = self.client.post(
            reverse("update_ticket_type", args=[self.user_ticket.pk]),
            {"ticket_type": Ticket.Type.NETWORK},
        )

        self.assertRedirects(
            response,
            reverse("ticket_view", args=[self.user_ticket.pk]),
        )
        self.user_ticket.refresh_from_db()
        self.assertEqual(self.user_ticket.ticket_type, Ticket.Type.NETWORK)

    def test_non_staff_cannot_categorize_ticket(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("update_ticket_type", args=[self.user_ticket.pk]),
            {"ticket_type": Ticket.Type.NETWORK},
        )

        self.assertEqual(response.status_code, 302)
        self.user_ticket.refresh_from_db()
        self.assertEqual(self.user_ticket.ticket_type, Ticket.Type.OTHER)

    def test_staff_can_filter_ticket_queue_by_type(self):
        self.user_ticket.ticket_type = Ticket.Type.NETWORK
        self.user_ticket.save(update_fields=["ticket_type"])
        self.other_ticket.ticket_type = Ticket.Type.HARDWARE
        self.other_ticket.save(update_fields=["ticket_type"])
        self.client.force_login(self.staff)

        response = self.client.get(
            reverse("ticket_list"),
            {"type": Ticket.Type.NETWORK},
        )

        self.assertContains(response, self.user_ticket.subject)
        self.assertNotContains(response, self.other_ticket.subject)
        self.assertEqual(response.context["selected_type"], Ticket.Type.NETWORK)

    def test_invalid_ticket_type_filter_shows_all_tickets(self):
        self.client.force_login(self.staff)

        response = self.client.get(reverse("ticket_list"), {"type": "invalid"})

        self.assertContains(response, self.user_ticket.subject)
        self.assertContains(response, self.other_ticket.subject)
        self.assertEqual(response.context["selected_type"], "")

    def test_regular_user_sees_submit_issue_navigation(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("my_tickets"))

        self.assertContains(response, "Submit Issue")
        self.assertContains(
            response,
            f'href="{reverse("home")}"',
        )

    def test_staff_brand_link_goes_to_staff_ticket_view(self):
        self.client.force_login(self.staff)

        response = self.client.get(reverse("ticket_list"))

        self.assertContains(
            response,
            f'href="{reverse("home")}"',
        )
        self.assertRedirects(
            self.client.get(reverse("home")),
            reverse("ticket_list"),
        )

    def test_regular_user_home_goes_to_my_tickets(self):
        self.client.force_login(self.user)

        self.assertRedirects(
            self.client.get(reverse("home")),
            reverse("my_tickets"),
        )

    def test_staff_login_redirects_to_staff_ticket_queue(self):
        response = self.client.post(
            reverse("login"),
            {"username": "staff", "password": "pass"},
            follow=True,
        )

        self.assertRedirects(
            response,
            reverse("ticket_list"),
            status_code=302,
            target_status_code=200,
        )

    def test_regular_user_login_redirects_to_my_tickets(self):
        response = self.client.post(
            reverse("login"),
            {"username": "customer", "password": "pass"},
            follow=True,
        )

        self.assertRedirects(response, reverse("my_tickets"))

    @patch("ticket_portal.views.generate_ticket_suggestion")
    def test_ai_suggestion_uses_ticket_fields_and_displays_result(self, suggest):
        suggest.return_value = "Restart the application and try again."
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("submit_ticket"),
            {
                "action": "ai_suggestion",
                "subject": "Email won't open",
                "description": "The app closes when I click Inbox.",
            },
        )

        self.assertEqual(response.status_code, 200)
        suggest.assert_called_once_with(
            "Email won't open",
            "The app closes when I click Inbox.",
        )
        self.assertContains(response, "Restart the application and try again.")
        self.assertContains(response, 'value="Email won&#x27;t open"')
        self.assertContains(response, "The app closes when I click Inbox.")
        self.assertContains(response, 'id="ai-suggestion-status"')
        self.assertContains(response, "Generating a suggestion locally.")

    def test_ai_helper_builds_prompt_and_generates_with_local_model(self):
        torch = SimpleNamespace(inference_mode=nullcontext)
        tokenizer = MagicMock()
        tokenizer.apply_chat_template.return_value = {
            "input_ids": SimpleNamespace(shape=(1, 2)),
        }
        tokenizer.decode.return_value = "Try restarting the application."
        model = MagicMock()
        model.generate.return_value = [[1, 2, 3]]

        with patch(
            "ticket_portal.ai._load_model",
            return_value=(torch, tokenizer, model),
        ):
            suggestion = generate_ticket_suggestion(
                "Email won't open",
                "The app closes when I click Inbox.",
            )

        messages = tokenizer.apply_chat_template.call_args.args[0]
        self.assertIn("Email won't open", messages[1]["content"])
        self.assertIn("The app closes when I click Inbox.", messages[1]["content"])
        self.assertEqual(
            suggestion,
            "Try restarting the application.\n\n"
            "If these steps do not resolve the issue, contact your IT support team.",
        )
        model.generate.assert_called_once()

    @patch("ticket_portal.views.classify_ticket_category")
    def test_ticket_submission_saves_ai_selected_category(self, classify):
        classify.return_value = Ticket.Type.NETWORK
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("submit_ticket"),
            {
                "action": "submit_ticket",
                "subject": "Wi-Fi disconnects",
                "description": "My laptop loses the wireless connection.",
            },
        )

        self.assertEqual(response.status_code, 200)
        classify.assert_called_once_with(
            "Wi-Fi disconnects",
            "My laptop loses the wireless connection.",
        )
        ticket = Ticket.objects.get(subject="Wi-Fi disconnects")
        self.assertEqual(ticket.ticket_type, Ticket.Type.NETWORK)

    @patch("ticket_portal.views.classify_ticket_category")
    def test_ticket_not_saved_when_ai_categorization_fails(self, classify):
        classify.side_effect = SuggestionError("Could not categorize ticket.")
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("submit_ticket"),
            {
                "action": "submit_ticket",
                "subject": "Wi-Fi disconnects",
                "description": "My laptop loses the wireless connection.",
            },
        )

        self.assertContains(response, "Could not categorize ticket.")
        self.assertFalse(Ticket.objects.filter(subject="Wi-Fi disconnects").exists())

    def test_ai_category_classifier_uses_subject_and_description(self):
        torch = SimpleNamespace(inference_mode=nullcontext)
        tokenizer = MagicMock()
        tokenizer.apply_chat_template.return_value = {
            "input_ids": SimpleNamespace(shape=(1, 2)),
        }
        tokenizer.decode.return_value = "network\n"
        model = MagicMock()
        model.generate.return_value = [[1, 2, 3]]

        with patch(
            "ticket_portal.ai._load_model",
            return_value=(torch, tokenizer, model),
        ):
            category = classify_ticket_category(
                "Wi-Fi disconnects",
                "My laptop loses its wireless connection.",
            )

        messages = tokenizer.apply_chat_template.call_args.args[0]
        self.assertIn("Wi-Fi disconnects", messages[1]["content"])
        self.assertIn("My laptop loses its wireless connection.", messages[1]["content"])
        self.assertEqual(category, Ticket.Type.NETWORK)

    def test_ticket_creator_can_reply_to_their_ticket(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("ticket_view", args=[self.user_ticket.pk]),
            {"message": "I can provide more details."},
        )

        self.assertRedirects(
            response,
            reverse("ticket_view", args=[self.user_ticket.pk]),
        )
        reply = TicketReply.objects.get(ticket=self.user_ticket)
        self.assertEqual(reply.created_by, self.user)
        self.assertEqual(reply.message, "I can provide more details.")

    def test_staff_can_reply_to_any_ticket(self):
        self.client.force_login(self.staff)

        response = self.client.post(
            reverse("ticket_view", args=[self.other_ticket.pk]),
            {"message": "We are looking into this."},
        )

        self.assertRedirects(
            response,
            reverse("ticket_view", args=[self.other_ticket.pk]),
        )
        reply = TicketReply.objects.get(ticket=self.other_ticket)
        self.assertEqual(reply.created_by, self.staff)

    def test_blank_reply_is_not_saved(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("ticket_view", args=[self.user_ticket.pk]),
            {"message": "   "},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a reply before submitting.")
        self.assertFalse(TicketReply.objects.filter(ticket=self.user_ticket).exists())

    def test_staff_can_close_ticket(self):
        self.client.force_login(self.staff)

        response = self.client.post(
            reverse("close_ticket", args=[self.user_ticket.pk]),
        )

        self.assertRedirects(
            response,
            reverse("ticket_view", args=[self.user_ticket.pk]),
        )
        self.user_ticket.refresh_from_db()
        self.assertFalse(self.user_ticket.is_open)

    def test_non_staff_cannot_close_ticket(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("close_ticket", args=[self.user_ticket.pk]),
        )

        self.assertEqual(response.status_code, 302)
        self.user_ticket.refresh_from_db()
        self.assertTrue(self.user_ticket.is_open)

    def test_staff_gets_delete_confirmation_without_deleting_ticket(self):
        self.client.force_login(self.staff)

        response = self.client.get(
            reverse("delete_ticket", args=[self.user_ticket.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "cannot be undone")
        self.assertTrue(Ticket.objects.filter(pk=self.user_ticket.pk).exists())

    def test_staff_can_delete_ticket_and_its_replies(self):
        reply = TicketReply.objects.create(
            ticket=self.user_ticket,
            message="Please restart the device.",
            created_by=self.staff,
        )
        self.client.force_login(self.staff)

        response = self.client.post(
            reverse("delete_ticket", args=[self.user_ticket.pk]),
        )

        self.assertRedirects(response, reverse("ticket_list"))
        self.assertFalse(Ticket.objects.filter(pk=self.user_ticket.pk).exists())
        self.assertFalse(TicketReply.objects.filter(pk=reply.pk).exists())

    def test_non_staff_cannot_delete_ticket(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("delete_ticket", args=[self.user_ticket.pk]),
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Ticket.objects.filter(pk=self.user_ticket.pk).exists())

    def test_staff_can_reopen_closed_ticket(self):
        self.user_ticket.is_open = False
        self.user_ticket.save(update_fields=["is_open"])
        self.client.force_login(self.staff)

        response = self.client.post(
            reverse("reopen_ticket", args=[self.user_ticket.pk]),
        )

        self.assertRedirects(
            response,
            reverse("ticket_view", args=[self.user_ticket.pk]),
        )
        self.user_ticket.refresh_from_db()
        self.assertTrue(self.user_ticket.is_open)

    def test_non_staff_cannot_reopen_closed_ticket(self):
        self.user_ticket.is_open = False
        self.user_ticket.save(update_fields=["is_open"])
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("reopen_ticket", args=[self.user_ticket.pk]),
        )

        self.assertEqual(response.status_code, 302)
        self.user_ticket.refresh_from_db()
        self.assertFalse(self.user_ticket.is_open)

    def test_owner_can_mark_their_ticket_solved(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("solve_ticket", args=[self.user_ticket.pk]),
        )

        self.assertRedirects(
            response,
            reverse("ticket_view", args=[self.user_ticket.pk]),
        )
        self.user_ticket.refresh_from_db()
        self.assertFalse(self.user_ticket.is_open)

    def test_user_cannot_mark_another_users_ticket_solved(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("solve_ticket", args=[self.other_ticket.pk]),
        )

        self.assertEqual(response.status_code, 404)
        self.other_ticket.refresh_from_db()
        self.assertTrue(self.other_ticket.is_open)

    def test_owner_can_view_closed_ticket_without_reply_form(self):
        self.user_ticket.is_open = False
        self.user_ticket.save(update_fields=["is_open"])
        self.client.force_login(self.user)

        list_response = self.client.get(reverse("my_tickets"))
        detail_response = self.client.get(
            reverse("ticket_view", args=[self.user_ticket.pk]),
        )

        self.assertContains(list_response, self.user_ticket.subject)
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, "This ticket is closed.")
        self.assertNotContains(detail_response, "Send Reply")

    def test_closed_ticket_rejects_replies_from_owner_and_staff(self):
        self.user_ticket.is_open = False
        self.user_ticket.save(update_fields=["is_open"])
        ticket_url = reverse("ticket_view", args=[self.user_ticket.pk])

        for account in (self.user, self.staff):
            with self.subTest(account=account.username):
                self.client.force_login(account)
                response = self.client.post(ticket_url, {"message": "A reply"})

                self.assertEqual(response.status_code, 403)
                self.assertContains(
                    response,
                    "This ticket is closed and cannot receive replies.",
                    status_code=403,
                )

        self.assertFalse(TicketReply.objects.filter(ticket=self.user_ticket).exists())
