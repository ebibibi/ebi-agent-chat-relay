# Console switches

A switch group is a set of on/off settings that a script, a scheduled job or a session registers.
A person flips them in the Console (menu → **⚙️ Settings** → **⚙️ Switches**), and the script reads what was chosen
the next time it runs. Nothing about what a switch means lives in the relay: labels and
descriptions are text, a value is a boolean. See [ADR-0038](adr/0038-add-console-switches-as-registered-data.md).

## Register a group

```bash
curl -s -X PUT "$CCDB_API_URL/api/switches/delivery" -H "Content-Type: application/json" \
  -d '{"title": "📣 Delivery", "description": "How the release job announces a release",
       "switches": [
         {"id": "direct", "label": "Post directly", "default": true},
         {"id": "by-mail", "label": "Ask the mail desk", "description": "Sends one mail per post", "default": false}
       ]}'
```

Register on every run; it is idempotent.

- Values a person already set are kept. Labels, descriptions, defaults and order follow the new
  definition.
- A switch left out of the definition is removed together with its value.

| Group field | Meaning |
|---|---|
| `title` | Required, up to 80 characters |
| `description` | Optional, up to 500 characters |
| `switches` | Required, 1-50 switches, shown in this order |

| Switch field | Meaning |
|---|---|
| `id` | Required and stable, 1-64 of letters, digits, `_`, `.`, `:`, `-`; unique in the group |
| `label` | Required, up to 80 characters |
| `description` | Optional, up to 500 characters |
| `default` | `true` or `false` (absent: `false`) |

The slug in the path is 1-40 lowercase letters, digits and hyphens. A deployment has at most 20
groups. Unknown fields are refused, so a typo does not silently do nothing.

## Read the value

```bash
curl -s "$CCDB_API_URL/api/switches/delivery" | jq '.switches[] | select(.id=="by-mail") | .value'
```

```json
{"slug": "delivery", "title": "📣 Delivery", "description": "…", "updated_at": "2026-12-05T00:00:00Z",
 "switches": [{"id": "by-mail", "label": "Ask the mail desk", "description": "…", "default": false,
               "value": true, "set": true, "changed_at": "2026-12-05T01:02:03Z", "changed_by": "me@example.com"}]}
```

`value` is what to act on: the person's choice, else `default`. `set` says whether anyone chose.
An unregistered group answers 404; decide in the script what that means (usually: use your own
default and register the group).

## REST API

| Method | Path | |
|---|---|---|
| GET | `/api/switches` | `{"groups": [...]}`, every group as above |
| GET | `/api/switches/{slug}` | One group; 404 if not registered |
| PUT | `/api/switches/{slug}` | Register or update the definition |
| PATCH | `/api/switches/{slug}/{id}` | `{"value": bool, "changed_by"?: str}`: change a value from automation (`changed_by` defaults to `api`) |
| DELETE | `/api/switches/{slug}` | Remove the group and its values |

Errors are `{"error": "..."}` with 400 (invalid), 404 (unknown) or 503 (not available).

## In the Console

**⚙️ Switches** appears under **⚙️ Settings** in the menu once any group exists (the list is refreshed at most once a
minute and whenever the panel opens). Each switch shows its label, description, default and who
changed it last, and flips with one tap. A change made in the Console records the sign-in as
`changed_by`; the browser cannot name someone else.

Console routes (signed in; writes carry `X-Console-Request: 1`):

| Method | Path | |
|---|---|---|
| GET | `/console/api/switches` | Every group |
| PATCH | `/console/api/switches/{slug}/{id}` | `{"value": bool}` |

## Trust

Switches carry the same trust as the rest of `/api/*`: whoever can reach the REST API can register
a group or flip a value. Use them for preferences, never to gate something that needs stronger
authorisation.
