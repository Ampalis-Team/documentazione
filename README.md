# M31-GVSPV

Vehicle management and after-sales services platform (capitolato C4, proposed by M31 S.r.l.), developed by Ampalis Team for the Software Engineering course of the University of Padua, academic year 2026/2027.

The project documentation, with the rules of this repository (Norme di Progetto), is published at https://ampalis-team.github.io/documentazione/.

## Conventions

- Code, names, comments and commit messages are in English; issues and documents are in Italian.
- Commit messages follow Conventional Commits: `type(scope): description`, with the issue on the last line (`Refs #N`).
- Every change starts from an updated `main` on a `type/name-N` branch and returns to `main` through a pull request approved by two reviewers.

## PoC structure

The Proof of Concept shows that the chosen technologies work together on the four flows approved by M31 S.r.l. on 2026-12-09. Its code is throwaway: it has no tests and is not the base of the MVP.

### Services

| Folder | Technology | Responsibility | Database |
| --- | --- | --- | --- |
| `services/identity` | Nest.js | Users, organizations (the manufacturer and its dealers) and roles; login with JWT; invitations of dealer administrators and owners | `identity` |
| `services/catalog` | Nest.js | Models, variants and trims, with their signal profiles | `catalog` |
| `services/vehicles` | Nest.js | Vehicles, their assignment to dealers, sales and owners; latest telemetry of each vehicle | `vehicles` |
| `services/appointments` | Nest.js | Availability slots and appointments | `appointments` |
| `services/recalls` | Nest.js | Recall campaigns and the vehicles they involve | `recalls` |
| `services/notifications` | Node.js | Notifications created from events, with simulated emails | `notifications` |
| `simulator` | Go | Telemetry of the vehicles, in the format agreed with M31 S.r.l. | none |

Nginx (`infra/nginx`) is the single entry point: `/api/<service>/` goes to that service. Each service publishes its API description with OpenAPI.

### Communication

- Synchronous: REST with JSON, when a service needs an answer at once. For example, `appointments` asks `vehicles` whether the vehicle belongs to the owner, and `recalls` asks `vehicles` for the vehicles that match a campaign.
- Asynchronous: events on NATS JetStream, when other services react later. Streams: `EVENTS` for domain events and `TELEMETRY`, with a short retention, for telemetry.

| Subject | Published by | Consumed by |
| --- | --- | --- |
| `dealer.invited` | `identity` | `notifications` |
| `vehicle.sold` | `vehicles` | `identity`, which creates the owner account |
| `owner.invited` | `identity` | `notifications` |
| `appointment.confirmed`, `appointment.completed` | `appointments` | `notifications` |
| `campaign.activated` | `recalls` | `notifications` |
| `telemetry.<vin>` | `simulator` | `vehicles` |

### Names

Domain names in the code are the English terms of the Glossario, part Dominio del prodotto, for example `Manufacturer`, `Dealer`, `Vehicle`, `Variant`, `Trim`, `Appointment`, `AvailabilitySlot` and `RecallCampaign`, written with the conventions of each language.
