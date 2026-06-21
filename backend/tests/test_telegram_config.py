from telegram_bot.bot import _choose_update_mode, _webhook_url_and_path


def test_telegram_webhook_url_with_path_is_not_double_appended():
    public_url, local_path = _webhook_url_and_path(
        "https://bot.example.com/webhook",
        "/webhook",
    )

    assert public_url == "https://bot.example.com/webhook"
    assert local_path == "webhook"


def test_telegram_webhook_url_without_path_gets_default_path():
    public_url, local_path = _webhook_url_and_path(
        "https://bot.example.com",
        "/webhook",
    )

    assert public_url == "https://bot.example.com/webhook"
    assert local_path == "webhook"


def test_blank_or_non_https_webhook_uses_polling():
    assert _choose_update_mode("") == "polling"
    assert _choose_update_mode("http://localhost:8443/webhook") == "polling"
    assert _choose_update_mode("https://bot.example.com/webhook") == "webhook"
