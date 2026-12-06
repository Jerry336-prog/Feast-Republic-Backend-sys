# Feast Republic Django API

Read README.md here and `/Users/Jerry/Feast/docs/PROJECT_SPECIFICATION.md`, `API_CONTRACT.md` and `IMPLEMENTATION_STATUS.md` before changes. The current user authorized full backend implementation and frontend connection. Preserve existing frontend colours and imagery.

Use modular Django apps, serializers for validation, services for business operations, decimal money and atomic transactions. PostgreSQL and image storage belong to Supabase; Cloudinary is excluded. Never trust client totals, payment success claims or roles. Enforce ownership, paid-only fulfilment, status transitions, CSRF and refund idempotency server-side. Keep `.env`, passwords and server credentials private. Never enable live payments, destroy data or deploy without authorization.

Run pytest, Django checks, migration drift and OpenAPI validation. Run frontend lint/tests/build after integration changes and verify browser → API → database → response. Record verified results and remaining external configuration honestly in implementation status. Existing catalogue seeding is idempotent and preserves edits. User account passwords are set privately through management commands.
