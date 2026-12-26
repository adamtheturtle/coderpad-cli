coderpad-cli
============

Manage starter code, create Interview pads, and inspect available environments
using ``coderpad-py``.
This independent CLI preserves titles, descriptions, and other metadata by
updating only the supplied starter-code field.

Requires Python 3.13 or later.
Install with ``uv tool install coderpad-cli`` or ``pip install coderpad-cli``.

To run a checkout:

.. code-block:: console

   uv sync --locked
   uv run coderpad --help
   uv run python -m coderpad_cli --version

Usage
-----

Use synthetic question ID ``123456`` below in place of your own question ID.
Exactly one content source is required:

.. code-block:: console

   coderpad questions upload 123456 --directory ./starter --dry-run
   coderpad questions upload 123456 --directory ./starter --exclude '*.zip'
   coderpad questions upload 123456 --file ./starter.py

Real uploads read ``CODERPAD_API_KEY`` from the environment.
Get a key from your CoderPad dashboard settings.
Missing, empty, and whitespace-only keys fail clearly.
Dry runs run offline without credentials.

Single files must be UTF-8.
Their text is preserved exactly, including CRLF, blank lines, trailing
whitespace, a UTF-8 BOM, and documentation markers.
Empty files are valid.
Supply paths and IDs explicitly.
Inputs are fully read or staged before a mutation is issued.
Errors exit nonzero.
The CLI never prints credentials or the body of an API error response.
Uploads retain the SDK's retry behavior.

Inspecting resources
--------------------

Read a complete question as JSON, including multi-file starter overlays,
hidden/deleted flags, and project-template metadata:

.. code-block:: console

   coderpad questions get 123456
   coderpad user get
   coderpad languages list
   coderpad languages get multifile_python

These commands use ``CODERPAD_API_KEY``.
The user response contains the key owner's name, anonymous identifier, and
pad-creation capability.
CoderPad does not return the owner's email or organization role.
Question files describe changes to a project template, so unchanged template
files may be omitted.
The question's variant summaries identify templates, while
``questions variants get`` retrieves a variant's code.

Inspect Screen campaigns with the separate ``CODERPAD_SCREEN_API_KEY``:

.. code-block:: console

   coderpad screen campaigns list
   coderpad screen campaigns get 121 --region eu

For EU accounts, use ``--region eu`` instead of the default ``us`` region.
Only the Screen key is required for these commands.
A campaign definition contains its ordered question selections, settings, and
team identity.
These read commands print only the requested JSON resource to standard output
and do not change remote resources.

Question variants
-----------------

Create a variant once, using a language or project-template slug:

.. code-block:: console

   coderpad questions variants create 123456 --language python3 --dry-run
   coderpad questions variants create 123456 --language python3 > variant.json
   coderpad questions variants create 123456 --language javascript --file ./starter.js
   coderpad questions variants create 123456 --language multifile_python --directory ./starter --exclude '*.zip'

Successful creation writes only JSON to standard output, such as
``{"question_id": 123456, "variant_id": 7}``.
Save the returned ID in your upload configuration for later updates, because
the CLI does not save IDs or match existing variants by language or title.
An invocation in write mode creates a new variant.
Run it again manually if needed.
Existing question metadata and other variants are not changed.

If you omit both sources, CoderPad uses the default content for the selected
language or project template.
Use ``--file`` for single-file starter code; an empty file explicitly creates
blank code instead of using the default.
Use ``--directory`` for project files, which are layered over the template at
creation rather than replacing all template files.
The CLI applies the same rules for source selection and UTF-8 validation as it
does for uploads of variants.
``--file`` and ``--directory`` are mutually exclusive.
``--exclude`` requires a directory.
CoderPad validates whether the supplied language or template is available.
Dry runs validate local inputs and print a JSON plan with the operation,
question ID, language, and selected files, but no invented variant ID.
They run offline without credentials.
Errors go to standard error with a nonzero exit status.
If a creation response is lost or invalid, check the question before retrying
to avoid creating a duplicate.

To update an existing variant rather than the question's starter code, add
``--variant-id``:

.. code-block:: console

   coderpad questions upload 123456 --variant-id 7 --directory ./starter --exclude '*.zip' --dry-run
   coderpad questions upload 123456 --variant-id 7 --directory ./starter --exclude '*.zip'
   coderpad questions upload 123456 --variant-id 8 --file ./starter.py

Question and variant IDs must be positive decimal integers.
The variant must already exist.
Only its starter code changes; the question metadata, other variants, selected
language or project template, and solution are preserved.
Directory uploads replace the variant's files using the SDK's JSON API.
Every selected file must be UTF-8, including during a dry run.
Exclude binary assets explicitly or use a normal question upload, which
continues to support binary files through the SDK's ZIP importer.
File text is preserved exactly for both variant upload modes.
Dry runs identify the variant and selected files without requiring a key or
making a request.

Directory selection
-------------------

* Both Git and non-Git directories work.
  Paths are relative to the current working directory.
  A Git worktree's ``.git`` file also identifies its root.
* In a Git repository, rules are inherited from the nearest Git root down to
  the upload directory.
  Outside Git, start looking for rules in the upload directory.
* Each traversed directory adds its own ``.gitignore`` rules.
  Later matching rules override earlier ones, and deeper files override
  ancestor rules.
  Interpret each pattern relative to the directory that defines it.
  Directory-only rules and negations follow Gitignore semantics.
  Excluded directories are pruned, so a child cannot re-include itself unless
  its parent is re-included first.
  This also applies to ancestors of an explicitly selected nested upload root.
* Ignore rules apply to tracked files too.
  Global Git excludes and ``.git/info/exclude`` are not read.
  Hidden files, including ``.gitignore``, are uploaded unless excluded.
* ``.git`` files and directories are always excluded at every depth.
  Repeatable ``--exclude PATTERN`` options form a final Gitignore rule layer,
  relative to the upload root.
  This layer can exclude files re-included by ``.gitignore``.
  Later negations in this layer take precedence over its earlier patterns.
  It cannot re-include a file excluded by ``.gitignore`` or Git metadata.
* ZIP files are included by default.
  Use ``--exclude '*.zip'`` to omit them.
  Add other exclusions explicitly, such as ``--exclude node_modules/``.
* Selected symlinks (including directory, broken, and external links) and
  symlinks in the source path are rejected rather than dereferenced.
  Ignored links are skipped.
  Symlinked ``.gitignore`` files are rejected when their rules would be read.
  Special files are rejected.
  Empty selections fail.
  File bytes are copied to a temporary directory, and the SDK independently
  validates and serializes that directory using its ZIP importer for normal
  question uploads.
  Variant uploads send the staged files as UTF-8 JSON content instead.

Development and distribution
----------------------------

Development checks, release setup, and build instructions for Docker, Nix, and
standalone binaries are in ``docs/source/development.rst``.
The generated CLI reference is in ``docs/source/cli.rst``.
Prebuilt binaries are available from GitHub Releases.

See ``docs/source/migration.rst`` for migrating an existing shell uploader and
keeping repository-specific snippet preparation outside this CLI.

Creating pads
-------------

Inspect an environment before creating a project pad:

.. code-block:: console

   coderpad languages get multifile_python
   coderpad pads create --language multifile_python --dry-run
   coderpad pads create --language multifile_python --directory ./starter
   coderpad pads create --language python3 --file ./starter.py
   coderpad pads create --question-id 123456

Directory uploads use the SDK's ZIP importer and the same Git ignore and
exclusion handling as question uploads.
Omit starter code to use the environment's default files.
Real creation consumes your account's pad quota.
Dry runs run offline without credentials.

External questions
------------------

Use ``coderpad languages list`` to discover supported environments.
Preview the file selection before changing an existing pad.

.. code-block:: console

   coderpad pads add-question demo --question-id example --language python --file main.py --dry-run

Remove ``--dry-run`` to confirm the switch.
Each submission activates a new environment.
Check the pad before repeating a request after a timeout.
Project templates accept ``--directory`` and repeatable ``--exclude`` options
with up to 400 files and 4,194,304 bytes of UTF-8 text.
Use repeated ``--delete PATH`` options with ``--directory`` to remove template
files.

Quota and bank questions
------------------------

Use your Interview key to inspect pad usage, remaining pads and the billing
cycle limit.
A date or limit may be null.
Zero remaining pads is distinct from a missing limit.
Question and variant file responses also preserve the binary flag.

.. code-block:: console

   coderpad quota get
   coderpad pads update demo --question-id 123456 --dry-run
   coderpad pads update demo --question-id 123456 --yes

The last command switches everyone in the pad to the selected bank question.
It requires a pad with environments enabled.

Creating Screen campaigns
-------------------------

Save a definition as ``campaign.json``.
Replace the example question identifiers and domain ID with your own.
The order of entries determines the question order.
A question can have one follow-up in ``blocks``.
For a random set, use either ``domain`` or ``domain_id``.

.. code-block:: json

   {
     "name": "Engineering",
     "questions": [
       {
         "type": "QUESTION",
         "question_id": "first",
         "blocks": [{"type": "QUESTION", "question_id": "second"}]
       },
       {
         "type": "RANDOM_QUESTION_SET",
         "configuration": {"domain_id": 42}
       }
     ],
     "settings": {"copy_paste_blocked": false}
   }

Optional fields include ``team_id``, ``product``, ``communication`` and
``automation``.
Omitted settings inherit team defaults.

.. code-block:: console

   coderpad screen campaigns create campaign.json --dry-run
   coderpad screen upload-logo logo.png --region eu --dry-run

Both previews work offline.
The campaign preview prints the request body, so keep its output private.
Remove ``--dry-run`` and set ``CODERPAD_SCREEN_API_KEY`` to create a campaign
or upload a temporary logo.
Both commands default to the US region and accept ``--region eu``.
Use the same region for the upload and the campaign.
The upload checks the PNG, JPEG or GIF signature and a size limit of 52,428,800
bytes.
It returns a temporary file ID without changing a campaign.
