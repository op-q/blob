# Email Templates

Source of truth for every email Blob sends (idea borrowed from Ponchii's
`docs/dev/email-templates/`, organized here so nothing lives only in a
dashboard). One dedicated folder per template, named after the template,
containing `body.html` and `body.txt`. Author and review here, then copy into
the right dashboard by hand.

## Two destinations — don't mix them up

| Kind | Pasted into | Variable syntax | Delivery |
| --- | --- | --- | --- |
| App emails (dormancy warning) | Postmark dashboard → Templates, alias = folder name | Postmark mustache: `{{delete_date}}` | Web cron route → Postmark API |
| Auth emails (signup confirm, sign-in code) | Supabase dashboard → Authentication → Email Templates | Go templates: `{{ .Token }}` | Supabase Auth → its SMTP (point it at the shared Ponchii Postmark server) |

Both kinds ride the same Postmark server in the end, but auth emails are
rendered and sent by Supabase — Postmark only carries them over SMTP, so
there is no Postmark template or alias for those two.

## Templates

| Folder | Destination | Subject | Variables | Trigger |
| --- | --- | --- | --- | --- |
| `account-dormancy-warning/` | Postmark template, alias `account-dormancy-warning` | `Blob will delete your account on {{delete_date}}` | `delete_date` (YYYY-MM-DD), `action_url` | `apps/web/src/app/api/cron/purge-dormant/route.ts` |
| `auth-signup-confirm/` | Supabase → "Confirm signup" | `{{ .Token }} is your Blob confirmation code` | `{{ .Token }}` | `/auth/v1/otp` with `create_user: true` for a NEW email (web + mobile login); confirming also starts the free trial (migration 0016) |
| `auth-signin-otp/` | Supabase → "Magic Link" | `{{ .Token }} is your Blob sign-in code` | `{{ .Token }}` | `/auth/v1/otp` for an EXISTING account (web + mobile login, web account deletion re-verification) |

## Workflow

1. Edit `body.html` / `body.txt` in the template's folder.
2. Paste both bodies plus the subject from the table above into the
   destination for that template kind (see the first table).
3. Postmark templates: preview with sample variables in the dashboard before
   saving. Supabase templates: send yourself a real code — the dashboard has
   no preview.
4. If a template's variables or trigger change, update the sender code, this
   README, and `docs/services/postmark.md` in the same change.

## Authoring rules

- Email-client HTML only: `<table role="presentation">` layout, every style
  inline, Arial/Helvetica stack, max-width 560px card on the `#efefef`
  background. No external CSS, no flexbox/grid — mail clients don't support
  them.
- Include the hidden preheader div (the inbox preview line) right after
  `<body>`, and always write the `body.txt` twin.
- Copy is Blob's voice within the personality rules: the factual point (what
  happens, when, what to do) comes first, character second; no stage
  directions; deadpan, not support-bot.
- OTP emails stay short with the code front and center, and never contain a
  number that exists in config elsewhere (trial length, price) — say "your
  free trial", not "3 days".
- The header is a text wordmark for now — swap in an `<img>` once a Blob logo
  is hosted somewhere stable.
