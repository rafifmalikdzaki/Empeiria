# Empeiria project sections

A worker can propose a custom view with one [A2UI 1.0 createSurface message](https://a2ui.org/specification/v1.0-a2ui/). Empeiria uses its own [read-only catalog](project-v1.json). A catalog identifies the components shared between a sender and a renderer. See the [A2UI catalog guide](https://a2ui.org/concepts/catalogs/).

## Try a view

In a project, choose **New section** and **A2UI**. Load the example, preview it, and save it. Project members can also send a reviewed document on standard input from the source checkout.

```sh
python3 empeiria.py projects
python3 empeiria.py project-catalog
python3 empeiria.py project-catalog --example
python3 empeiria.py project-view "$PROJECT_ID" 'Check review' < docs/a2ui/check-review.json
```

Set `PROJECT_ID` to the chosen project’s identifier. The last command creates one local section. It cannot replace an existing title. For preview only, send a JSON request with `op` set to `project_preview` and `document` set to the surface to `python3 empeiria.py request`. The preview writes nothing.

## Instructions for a worker

Read the catalog first. Return a single JSON message with version `1.0` and a `createSurface` containing only `surfaceId`, `catalogId` and a flat `components` array. Use the exact catalog ID. Start with the component identified by `root`. Include every child once and refer to it by ID. The [example](check-review.json) uses a row of three counts followed by an outcome chart and a list of recorded diagnostics.

- `Column` stacks up to ten children. `Row` places up to three side by side.
- `Metric`, `ProjectSummary`, `OutcomeChart` and `EvidenceList` read the current project on the device. Only the host computes counts, selects citations or opens evidence.
- `Text` holds a plain, unverified annotation. Use it for questions or instructions for the reader. Omit secrets and raw traces.
- The envelope is limited to 32 KiB of UTF-8, 48 components, six levels and 40 ASCII identifier characters per ID. Begin each ID with a letter or underscore and use letters, digits and underscores.

Empeiria checks the complete tree before preview or storage and rechecks saved layouts when opening a project. This profile has no remote catalog resolution, dynamic bindings, function calls, actions, data models, markup execution or streaming updates. The catalog URI identifies a local contract. The renderer never downloads it. Recorded messages and chat replies cannot install views. Notes and layouts are excluded from the study, graph and teaching context.
