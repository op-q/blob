# Nova Operator

Nova is a voice-first AI operator with one central interface: the face.

The first product surface is intentionally narrow:

- Login view
- Main face view
- Temporary components that appear only when the conversation needs them
- A compact rich text input bar for accessibility, privacy, and precision
- Email OTP authentication with no passwords
- 24-hour full-access trial, followed by a USD 20/month web subscription

## Workspace

```text
apps/
  mobile/      Expo React Native prototype
  api/         Future FastAPI backend
packages/
  contracts/  Shared assistant, face, component, activity, and approval types
docs/
  product/    Product behavior and UX notes
  architecture/
```

## Local Development

```bash
pnpm install
pnpm dev:mobile
```
