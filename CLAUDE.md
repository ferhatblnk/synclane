# CLAUDE.md

Instructions for anyone changing this repository, human or AI. Read [ARCHITECTURE.md](ARCHITECTURE.md) for why things are the way they are; this file says what to do.

SyncLane is a .NET library that runs sync jobs against other people's APIs from one PostgreSQL table. It is a developer kit: it runs inside the user's process, with the user's credentials, against the user's database. Everything below follows from that.

## Commands

```bash
dotnet build                      # warnings are errors, missing XML docs on public API included
dotnet test                       # PostgreSQL tests are skipped without SYNCLANE_TEST_DB
SYNCLANE_TEST_DB="Host=localhost;Username=postgres;Database=synclane_test" dotnet test
SYNCLANE_TEST_DB="...pooler in transaction mode..." SYNCLANE_TEST_LISTEN_DB="...the server..." dotnet test   # as CI's PgBouncer job
dotnet test --filter "FullyQualifiedName~ConventionTests"   # the rules below that a machine checks
```

Run the PostgreSQL tests before calling any change to storage, running or the public API done. Each test creates and drops its own schema; any empty database works.

`docs/schema.sql` is generated. After adding a migration, regenerate it from `SyncLaneSchema.Script()`; `OptionsTests` fails until you do.

`src/SyncLane.Cli/.mcp/server.json` names the version twice, as the MCP Registry needs it. When `Directory.Build.props` changes version, change both; `ConventionTests` fails until you do.

`llms-full.txt` is generated from the pages `llms.txt` links to. After changing one of them, run `SYNCLANE_WRITE_LLMS=1 dotnet test --filter "FullyQualifiedName~LlmsTextTests"`; `LlmsTextTests` fails until you do. `context7.json` tells Context7 which folders to read and the rules it gives assistants; keep its rules true when the API changes.

`schemas/recipe.schema.json` is generated from the recipe types and their XML comments. After changing a recipe type or its comments, run `SYNCLANE_WRITE_SCHEMA=1 dotnet test --filter "FullyQualifiedName~RecipeSchemaTests"` and build again; `RecipeSchemaTests` fails until you do.

## Layout

| Path | What lives there |
| --- | --- |
| `src/SyncLane/*.cs` | Public API: `ISyncLane`, options, `Job`, `JobQuery`, `RateBudgets`, `SyncLaneSchema`, `SyncLaneTelemetry`. |
| `src/SyncLane/Errors` | `SyncError`, `SyncErrorKind`, `SyncErrorCodes`, `SyncLaneException` and the message catalog `SyncLaneErrors`. |
| `src/SyncLane/Results` | `SyncResult`, `SyncResult<T>`, `SyncListResult<T>`. |
| `src/SyncLane/Configuration` | Options and their validation. |
| `src/SyncLane/Planning` | What jobs should exist. Pure functions plus one read and one insert. |
| `src/SyncLane/Storage` | Every SQL statement (`JobSql`, `BudgetSql`, `InstanceSql`, `MonitorSql`), table access (`JobStore`, `BudgetStore`, `InstanceStore`, `MonitorStore`), migrations, clean-up. |
| `src/SyncLane/Running` | Workers, the page loop, the failure policy. |
| `src/SyncLane/Monitoring` | `ISyncLaneMonitor`, what it returns, and its implementation; the change feed; `SyncLaneHealthCheck`. Its SQL is in `Storage` (`MonitorSql`). |
| `src/SyncLane/Instances` | Registering this process, the heartbeat, and which applications may run which queues. |
| `src/SyncLane/Telemetry` | Metrics instruments and outcome names. |
| `src/SyncLane.Http` | The declarative HTTP source: recipes, request building, record paths, paging, authentication, its own codes (`HttpErrorCodes`) and catalog (`HttpErrors`). Uses only the engine's public API. |
| `src/SyncLane.Cli` | The `synclane` command, a `dotnet tool`: `init` turns a curl into a recipe, `test` runs one for two pages without a database, `mcp` serves both to an AI assistant (D58). Its own codes (`CliErrorCodes`, `SL6xxx`) and catalog (`CliErrors`). Uses only the public API of the other packages; `CliHost` is everything it reaches outside itself, so tests replace the terminal and the network. |
| `src/SyncLane.AspNetCore` | `MapSyncLane`: the monitor over HTTP and server-sent events, listed in the host's OpenAPI document. Local requests only until the group requires authorization. Its own codes (`EndpointErrorCodes`, `SL7xxx`) and catalog (`EndpointErrors`). Uses only the engine's public API. |
| `tests/SyncLane.Tests` | Unit tests, PostgreSQL tests (`[PostgresFact]`) and `ConventionTests`. |
| `tests/SyncLane.Guide` | Every C# example of `docs/integrating.md`, as written, compiled with the solution; the application's types they use are stand-ins. |
| `schemas` | `recipe.schema.json`, generated; embedded in `SyncLane.Http`. |
| `docs` | User documentation and `errors.md`. Design notes, phase plans and analyses are kept out of the repository, in the git-ignored `private/` folder. |

## Rules

Each rule has a reason. If a rule is in your way, change the rule here first, with its reason, in the same pull request. Rules marked **(checked)** are enforced by `ConventionTests`.

### 1. Dependencies

- The engine depends on the BCL, `Npgsql` and `Microsoft.Extensions.*.Abstractions` (health checks' included, D56). Nothing else. `SyncLane.Http` adds `Microsoft.Extensions.Http` (decision D13). `SyncLane.AspNetCore` adds the ASP.NET Core shared framework and nothing else (D48).
- No platform is named in `src`: not in code, not in comments. Platform knowledge belongs in recipes. **(checked)**
- **No in-house or company packages in this solution.** Nothing private, from any employer or client. SyncLane is public and must build for anyone. An adapter to such a package (for example mapping `SyncResult<T>` to `ApiResult<T>`) lives in a separate solution that references SyncLane, never the other way round.
- `SyncLane.Cli` adds `System.CommandLine` and `ModelContextProtocol.Core` (D37, D58). It carries them inside the tool, so each is listed with its license in `THIRD-PARTY-NOTICES.txt` (checked by CI).
- `SyncLane.Http` uses only the engine's public API. If it needs something internal, make a small, read-only public API in the engine instead (as `SyncLaneOptions.Describe()`).
- Adding any dependency needs an entry in the decision log of ARCHITECTURE.md: what it does, why the BCL is not enough, its license, and who maintains it.

### 2. Errors

Every failure falls into exactly one category. Pick the mechanism from the category, never by taste.

| Category | Example | Mechanism |
| --- | --- | --- |
| Expected outcome of a call | Undeclared queue, duplicate job, limit out of range | Return a failed `SyncResult` with a catalog error. Never throw. |
| Configuration | Missing connection string, bad schema name, missing migration | Throw `SyncLaneException` with a catalog error, at start-up. |
| Bug in the caller | `null` argument | `ArgumentNullException.ThrowIfNull` and the other BCL throw helpers. |
| Infrastructure | Database down, network error | Let the exception propagate. Inside a worker it ends the attempt and the job is retried. |
| Handler failure | The user's handler throws | Stored in the job's `error` column; the failure policy decides the retry. |
| Cancellation | Token cancelled | `OperationCanceledException`. Never a failed result, never logged as an error. |
| Impossible state | A status the code does not know | Throw `SyncLaneException` with a `SyncErrorKind.Internal` error. |

- **All messages come from `SyncLaneErrors`.** Never write an error message in place: no `new XException("...")` anywhere in `src`. **(checked)**
- Every message says what went wrong and how to fix it, in plain English, naming the setting, queue or type involved.
- Never put a secret, a token, a header value or a response body in a message.
- To add an error: add a constant to the package's code list (`SyncErrorCodes`, `HttpErrorCodes`, `CliErrorCodes` or `EndpointErrorCodes`) with the next free number in its range, a factory to its catalog (`SyncLaneErrors`, `HttpErrors`, `CliErrors` or `EndpointErrors`), and a row to `docs/errors.md` with cause and fix. **(checked: every code has a factory and a row, and every row has a code)**
- Codes are public contract. Never renumber, reuse or remove one. Rewording a message is fine.
- `catch (Exception)` only where the exception is turned into state (a job's status) or logged and the loop continues. Never swallow silently. Use `when` filters to keep cancellation out.

### 3. Results

- Every method on `ISyncLane`, and every future public operation that can fail for an expected reason, returns `SyncResult`, `SyncResult<T>` or `SyncListResult<T>`.
- A result is immutable. Build it with `Success`/`Failure`; never add setters.
- A list is paged with a cursor (`NextCursor`), never an offset. `Total` is computed only when the query asks for it.
- Do not return a failed result for a bug or an infrastructure failure. A result that can mean "the database is down" teaches callers to ignore failures.

### 4. Async

- **Do not await inside a loop over independent items.** Put the work in one statement (`unnest` arrays, `NpgsqlBatch`), or start it all and `await Task.WhenAll(...)`, bounded when the count is not small.
- A loop may await in sequence only when the order is the point. Mark it with a `// Sequential:` comment on the line above that says which case it is: **(checked)**
  - the next step depends on the previous result (pages and cursors, retries);
  - reading rows from one data reader or stream;
  - a timer or polling loop;
  - steps that must share one connection or transaction in order.
- Never block on a task: no `.Result`, `.Wait()` or `.GetAwaiter().GetResult()`. **(checked)**
- Every async method takes a `CancellationToken` and passes it on. Use `CancellationToken.None` only for the write that records how a job ended (handed back, failed, abandoned), so a stopping worker still leaves the row correct, and for saving a rotated refresh token, whose predecessor the provider may already have retired.
- Time comes from `TimeProvider`, never `DateTime.UtcNow`, so tests can move the clock.

### 5. Performance

- One round trip per logical operation. Batch inserts with `unnest`, combine statements with `NpgsqlBatch`, never query in a loop (no N+1).
- Every query that runs on a schedule or per job is served by an index. A new hot query comes with its index in a migration and a note in ARCHITECTURE.md.
- Keyset pagination, no `OFFSET`, no `COUNT(*)` unless asked for.
- No reflection, LINQ-heavy allocation or string building on the per-page path. Metrics use `TagList`.
- Telemetry must cost nothing without a listener: guard span work with `activity?.`.
- Measure before optimising anything that is not one of the above; put the numbers in the pull request.

### 6. Security

- SQL values are always parameters. The only things ever interpolated into SQL are the schema name and a Postgres destination's schema and table names, and only after they are checked as lower-case identifiers (`SchemaName.IsValid`, `PostgresSinkOptions.Validate`).
- Never log, trace, tag or store credentials, headers, request or response bodies, or cursors (cursors often contain tokens). A recipe never holds a credential, and a key in a query string is taken out of a URL before it becomes a cursor.
- Never keep the message of a network exception (`HttpRequestException` and the like): it can hold the URL or a proxy's password. Keep its kind. **(checked by `CredentialLeakTests`, which also searches logs, spans, metrics and every stored row for each auth type)**
- Metric tags carry the queue and job type only, never the owner or lane: they identify customers and have unbounded cardinality. **(checked by `TelemetryTests`)**
- The `error` column is capped at 2,000 characters. Keep it that way.
- SyncLane opens no port and calls no host on its own. No telemetry home, no license check, no update check. Ever.
- Validate input at the public boundary (`ISyncLane`, options, `SyncLaneSchema`), then trust it inside.

### 7. Design (SOLID, applied with judgement)

- **Single responsibility.** One class, one reason to change: `JobSql`, `BudgetSql`, `InstanceSql` and `MonitorSql` own SQL text, `JobStore`, `BudgetStore`, `InstanceStore` and `MonitorStore` execute it, `JobPlanner` decides, `QueuePlanner` reads and writes, `JobRunner` runs one job, `JobWorker` schedules slots. Keep it so.
- **Open/closed.** New behaviour arrives as a new handler, owner source, sink or migration, not as a `switch` on a type name.
- **Liskov.** Every `SyncResult` subtype keeps the base contract: `Succeeded` exactly when `Errors` is empty.
- **Interface segregation.** Extension points are small: `IJobHandler` and `IOwnerSource` have one method each. Future ones (`ISink`, `IRequestSigner`, `ICredentialStore`) follow the same rule.
- **Dependency inversion at the seams only.** Interfaces exist where the user plugs in code. Internal classes are `internal sealed` and have no interface of their own; tests use a real PostgreSQL instead of mocks. Do not add `IJobStore` and the like.
- Classes are `sealed` and `internal` unless they are meant to be used or extended from outside.

### 8. Schema

- Migrations are append-only. Add a new one to the end of `Migrations.All`; never edit a released one.
- Every migration is safe to run twice (`IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`), and only adds, so an older instance keeps working during a rolling deploy.
- Regenerate `docs/schema.sql` afterwards.

### 9. Public API and documentation

- Every public member has an XML doc comment; the build fails without one.
- A change to public behaviour updates, in the same change: the `docs/*` page that describes it (and the README when it changes the quick start or the "What do I use for" tables), `docs/errors.md` for new codes, and `CHANGELOG.md`.
- Breaking changes are allowed before 1.0 and must be listed under the version in `CHANGELOG.md`.
- **Every new setting has a default the user never has to think about.** Leaving it out must be right for most users and safe for all; a setting only exists for the case its default cannot cover, and its doc comment names that case. Where SyncLane can tell what is needed (a pooler, a limit header), it finds out and says so in a warning that names the setting, instead of asking up front. Reason: SyncLane is meant to be quick to adopt, and every setting a newcomer must understand before data flows is a cost on every installation.
- **Settings say what a process is; the database says whether it works.** Application name and role come from settings; turning workers, the planner or listening on and off is a switch per application and role in the database, never a value to change in `appsettings.json`, and never keyed on an instance id, which changes with every start. Reason: with many applications on one schema, a decision spread over every project's settings needs a deploy to change and is lost or wrong after a restart (D70).
- **Every change a user of SyncLane sees is in the integration guide, once.** After the change, read `docs/integrating.md` from the top: put the change where an integration meets it (a question, a decision, a step and its "Done when", the mistakes table, the checklist), say how to use it with the call or setting it needs, and rewrite or remove every sentence the change makes wrong. Where two passages give different advice, settle on one and keep it in one place; the others link to it. Reason: the guide is handed to AI assistants that follow it to the letter, and an old rule left beside a new one, or two answers to one question, sends an integration the wrong way without anyone noticing.
- **The integration guide's examples compile.** Every C# block of `docs/integrating.md` is copied unchanged into `tests/SyncLane.Guide`, which builds with the solution. Change both together. Reason: the guide is handed to AI assistants that follow it to the letter, and an example that no longer compiles stops an integration at its first step. **(checked)**
- The README is the way in: what SyncLane is, a quick start that gets data flowing, and where to read on. Reference tables live in `docs/`. Keep it short enough to read in a few minutes.

### 10. Tests

- Test names are sentences that state the behaviour: `A_failed_job_runs_again_from_the_page_it_stopped_at`.
- Anything touching SQL is tested against PostgreSQL with `[PostgresFact]`, not mocked.
- Every bug fix comes with a test that fails without it.
- Never put real connection strings, tokens, account ids or customer data in tests or fixtures. Not a made-up value in a real secret's format either: a scanner cannot tell it from a real one. Tests build their secrets when they run (`TestSecrets`). A test or sample that needs a real credential reads it from an environment variable, and its documentation says where to get one. **(checked)**

## Style

- File-scoped namespaces, primary constructors, `record` for data, `required` for mandatory init properties.
- Logging through `[LoggerMessage]` source-generated methods, with messages that read as sentences.
- Comments explain why, not what. A comment that restates the code is deleted.
- English in code, comments, messages and documentation.

## Before you finish a change

- [ ] `dotnet build` passes with no warnings.
- [ ] `dotnet test` passes with `SYNCLANE_TEST_DB` set.
- [ ] New errors have a code, a catalog entry and a row in `docs/errors.md`.
- [ ] New awaited loops are batched, parallel, or marked `// Sequential:`.
- [ ] Docs and `CHANGELOG.md` describe the change.
- [ ] `docs/integrating.md` read again from the top: the change is in it, with how to use it, and nothing in it contradicts the change or gives a second answer.
- [ ] No secret, header, body or cursor reaches a log, a trace, a tag or a message.
