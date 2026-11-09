from functools import lru_cache


MODEL_NAME = "Qwen/Qwen2.5-0.5B-Instruct"


class SuggestionError(Exception):
    pass


@lru_cache(maxsize=1)
def _load_model():
    try:
        import torch
        from huggingface_hub.errors import HfHubHTTPError, LocalEntryNotFoundError
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as exc:
        raise SuggestionError(
            "AI suggestions require the packages in requirements.txt."
        ) from exc

    try:
        tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
        model = AutoModelForCausalLM.from_pretrained(MODEL_NAME)
        model.to("cpu")
        model.eval()
    except (
        HfHubHTTPError,
        LocalEntryNotFoundError,
        OSError,
        RuntimeError,
        ValueError,
    ) as exc:
        raise SuggestionError(
            "Could not load the local AI model. Check your internet connection "
            "for the initial model download, then try again."
        ) from exc

    return torch, tokenizer, model


def generate_ticket_suggestion(subject, description):
    messages = [
        {
            "role": "system",
            "content": (
                "You are a helpful IT help desk assistant. Recommend practical, "
                "safe troubleshooting. Never ask for passwords or sensitive "
                "information. Return exactly three distinct numbered steps, "
                "one short sentence per step, with no introduction or extra steps."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Subject: {subject}\n"
                f"Details: {description}\n"
                "Give three distinct troubleshooting steps."
            ),
        },
    ]
    torch, tokenizer, model = _load_model()

    try:
        inputs = tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            truncation=True,
            max_length=512,
            return_tensors="pt",
            return_dict=True,
        )
        prompt_length = inputs["input_ids"].shape[-1]
        with torch.inference_mode():
            generated_tokens = model.generate(
                **inputs,
                max_new_tokens=140,
                do_sample=False,
                repetition_penalty=1.08,
            )
        suggestion = tokenizer.decode(
            generated_tokens[0][prompt_length:],
            skip_special_tokens=True,
        ).strip()
    except (OSError, RuntimeError, ValueError) as exc:
        raise SuggestionError(
            "The local AI model could not generate a suggestion. Please try again."
        ) from exc

    if not suggestion:
        raise SuggestionError(
            "The local AI model returned an empty suggestion. Please try again."
        )
    return (
        f"{suggestion}\n\n"
        "If these steps do not resolve the issue, contact your IT support team."
    )


def classify_ticket_category(subject, description):
    choices = {
        "hardware": "Hardware",
        "software": "Software",
        "network": "Network",
        "account_access": "Account access",
        "other": "Other",
    }
    messages = [
        {
            "role": "system",
            "content": "Classify the ticket and follow the requested output format exactly.",
        },
        {
            "role": "user",
            "content": (
                "Classify this IT support ticket. Categories: hardware "
                "(physical computer/device), software (program/app/OS "
                "problem), network (Wi-Fi, internet, router, connection), "
                "account_access (login, password, permission), other (none "
                "of these). Output only one category code.\n"
                f"Ticket: {subject}. {description}\n"
                "Category:"
            ),
        },
    ]
    torch, tokenizer, model = _load_model()

    try:
        inputs = tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            truncation=True,
            max_length=512,
            return_tensors="pt",
            return_dict=True,
        )
        prompt_length = inputs["input_ids"].shape[-1]
        with torch.inference_mode():
            generated_tokens = model.generate(
                **inputs,
                max_new_tokens=16,
                do_sample=False,
            )
        category = tokenizer.decode(
            generated_tokens[0][prompt_length:],
            skip_special_tokens=True,
        ).strip().casefold().strip(" .,:;`\"'")
    except (OSError, RuntimeError, ValueError) as exc:
        raise SuggestionError(
            "The local AI model could not categorize this ticket. Please try again."
        ) from exc

    if category not in choices:
        raise SuggestionError(
            "The local AI model returned an invalid ticket category. "
            "Please try submitting again."
        )
    return category
