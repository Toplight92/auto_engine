# Twilio messaging integration

Auto Engine supports outbound SMS and WhatsApp through Twilio. It is not connected until runtime credentials are supplied and an approved account verification succeeds.

## Runtime secrets

Set these in the deployment environment, not in source control or project prompts:

- \`AUTO_ENGINE_TWILIO_ACCOUNT_SID\`: Twilio account SID (starts with \`AC\`).
- \`AUTO_ENGINE_TWILIO_AUTH_TOKEN\`: Twilio account auth token.
- \`AUTO_ENGINE_TWILIO_FROM\`: SMS-enabled Twilio sender number in E.164 format.
- \`AUTO_ENGINE_TWILIO_WHATSAPP_FROM\`: WhatsApp-enabled Twilio sender number in E.164 format. The adapter adds the \`whatsapp:\` prefix.

The account must have the relevant sender/channel enabled and sufficient balance or messaging entitlement.

## Supported operations

- \`prepare\`: validate and prepare a message locally.
- \`test_connection\`: read-only account verification; only a successful active-account response marks the capability production-ready.
- \`send\`: outbound SMS or WhatsApp message, returning the provider message SID and accepted status.
- \`receive\`: deliberately unsupported until an inbound webhook endpoint and Twilio signature validation are implemented.

Every messaging operation is approval-gated by the tool catalog. A configured account is not production-ready until an approved \`test_connection\` succeeds. Provider acceptance is not proof of delivery; delivery receipts and status callbacks are future work.

Phone numbers must use international E.164 format. Messages are limited to 1600 characters. No credentials are stored in the repository.
