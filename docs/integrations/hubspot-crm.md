# HubSpot CRM integration

Auto Engine's CRM tool uses the HubSpot CRM v3 contacts API. It does not accept
provider credentials from client project descriptions or workflow arguments.

## Configure

Store a HubSpot private-app access token in the runtime secret manager as:

- `AUTO_ENGINE_HUBSPOT_ACCESS_TOKEN`

Grant the private app only the CRM contact scopes required by the project.
The adapter uses the fixed HTTPS host `api.hubapi.com` and the contacts API.
It does not accept arbitrary provider URLs or automatically follow redirects.

## Supported operations

- `prepare`: validate a local request shape without contacting HubSpot.
- `test_connection`: perform an authenticated, read-only contacts request.
- `create_contact`: create a contact from a non-empty `properties` object.
- `get_contact`: retrieve a contact by `contact_id`.
- `list_contacts`: list up to 100 contacts and optionally pass the HubSpot
  pagination cursor in `after`.
- `update_contact`: update a contact by `contact_id` and a non-empty
  `properties` object.

## Approval and readiness

The CRM tool is approval-gated. It must not be called with a client-supplied
token. A configured token alone does not make the capability production-ready.
An authorized operator must run `test_connection` successfully; only then does
the capability audit mark CRM as provider-verified and production-ready.
An authentication or provider failure removes that readiness status.

## Result semantics

Provider failures are returned as failures, never as simulated success.
Responses identify whether a provider response was received and include the
HTTP status when available. Access tokens are never included in results.
