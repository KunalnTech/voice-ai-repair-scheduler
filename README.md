# Voice AI Agent for Repair Scheduling

An offline-first text simulation of a bilingual repair scheduling workflow. The customer names, appointments, fees and FAQ are fictional. No telephone service or model API is needed for the default run.

## What is included

- LangGraph routes calls through the calling, detail, retrieval and decision agents, then records each result.
- LangChain supplies a prompt, a chat model and a Pydantic structured-output parser. A local vector store retrieves the fictional FAQ.
- The default offline mode uses a deterministic fake chat model. An explicitly configured Gemini or OpenAI model can replace it.
- The in-memory schedule starts with 10 visits, 3 technicians and 4 waiting customers. Cancellation and successful rescheduling offer the freed slot to the next waiting customer.
- PostgreSQL schema, a tomorrow-by-technician query and an optional persistence adapter are included. A partial unique index prevents two active bookings for the same technician and time.
- MongoDB stores transcripts, extracted details and decisions through an optional adapter. An example handoff query is included.
- The optional LangSmith mode records a successful graph run and an intentional validation failure using fictional inputs.
- Tests, ten bilingual sample inputs with expected structured outputs in training_examples.jsonl, and integration design are included. The narrated demo is provided separately.
- The fictional FAQ and price list are in knowledge/faq_price_list.md.
- Dashboard screenshots are in screenshots/. The integration diagram is flow.svg.

## Run locally

Use Python 3.11 or newer. From this folder, in PowerShell:

    python -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt
    .\.venv\Scripts\python main.py
    .\.venv\Scripts\python -m pytest -q

On macOS or Linux, use .venv/bin/python in place of .\.venv\Scripts\python. The run prints decisions and writes results/run.json. The built-in examples run in order against one schedule. The parameterized tests start a fresh schedule for each case.

For the interactive local dashboard and example webhook, run:

    python web_app.py

Open http://127.0.0.1:8765 in your browser. Select a scenario, run the call and inspect the decision and schedule. POST /call-events accepts a JSON event with visit_id, key and message. The dashboard keeps its state in memory until reset or shutdown.

Try a single event against a fresh schedule:

    python main.py --event '{"visit_id":2,"key":"3","message":"Problem: fan stopped; landmark: Station; slot: 16:00"}'

The key can be "1" for confirm, "2" for cancel, "3" for reschedule, another value for invalid input, or null for no answer. Provide the problem, landmark and slot when confirming or rescheduling. Use the sample JSONL for additional inputs.

    python main.py --samples samples.jsonl

To use a hosted chat model, install the requirements and set REPAIR_MODEL to a model name and OPENAI_API_KEY to your own key. The detail agent then sends its prompt and event text to that provider. Leave REPAIR_MODEL unset for the offline demo. Review the model output and test behavior before using it in an integration.

For Gemini, set REPAIR_PROVIDER to `gemini`, GEMINI_API_KEY to your own
key, and optionally REPAIR_MODEL to a Gemini model available to your account.
The default Gemini model is `gemini-3.5-flash-lite`. The LangChain chat client
uses Google's OpenAI-compatible endpoint. Fictional event text is sent to
Google when Gemini is enabled.

To check Gemini and record a successful and deliberately failed LangSmith
trace, run `python evaluate_gemini.py` in a local terminal. The script prompts
for both keys privately and does not save them. It writes results and private
trace links outside the project folder. Review the traces in LangSmith before
sharing them. API usage may incur charges.

## Optional databases

The default run uses memory and a local JSON report. For a dedicated local demo database, start the included Compose services, then set the connection values in your shell:

    docker compose up -d
    $env:POSTGRES_DSN = "postgresql://repair_demo:local_demo_only@localhost:5432/repair_demo"
    $env:MONGODB_URI = "mongodb://localhost:27017"
    python main.py --postgres --mongo

The PostgreSQL adapter creates the schema and writes the demo snapshot. It resets rows with demo IDs 1–14 on each run. Use a dedicated database only. The MongoDB adapter appends a new set of transcript documents per run. The schedule query is in sql/schedule_query.sql and the handoff query is in mongo/handoffs.js. On Windows, the system timezone database may be unavailable. Install the Python tzdata package if ZoneInfo cannot find Asia/Kolkata.

PostgreSQL is used for related booking records and a unique index on active technician slots. MongoDB is used for variable-length transcript and decision documents that reviewers can query by action.

## LangSmith traces

The assignment requires one successful and one failed trace. Create a LangSmith account at https://smith.langchain.com and create an API key in Settings → API Keys. From the project folder run:

    .\.venv\Scripts\python.exe trace_langsmith.py

On Windows, copy the key in LangSmith and press Enter at the local prompt to read the clipboard. On other systems, enter it at the hidden prompt. Do not put the key in the repository or send it in a message. The script sends two fictional examples to LangSmith, verifies the recorded runs, and saves the private run URLs in results/langsmith_trace_links.json. One example confirms a visit and the other deliberately fails on malformed graph state.

Review both traces in LangSmith. The reviewer needs access to them. If you choose to share a public link, inspect the trace contents first because anyone with the link can view it. The script does not make traces public.

The original offline run links are provided separately in the submission.
The updated public Gemini traces are
[successful confirmation](https://aws.smith.langchain.com/public/e4b63c7f-f132-48af-be62-efe34796703f/r/01a2c57a-780e-7ce7-87f8-9ed5e2e2809d?start_time=2026-12-30T05%3A44%3A27.406939Z)
and [intentional failure](https://aws.smith.langchain.com/public/00fc8e6c-ce63-4803-8aeb-0b5ae3300c0b/r/01a2c57a-ac8d-7c9b-8bbf-03f16270d6c1?start_time=2026-12-30T05%3A44%3A40.845585Z).
Both URLs are also recorded in `results/gemini_trace_links.json`.

The alternative command python main.py --trace-examples also runs the trace script when LANGSMITH_API_KEY is already set. Default runs disable tracing. No real customer information is included.

The project name is repair-scheduling-demo.

This copy targets the AWS US LangSmith region. Its API address is in langsmith_endpoint.txt. If using a workspace in another region, update that file to the matching LangSmith API endpoint.

To inspect local LangGraph node updates without an account, run python trace_local.py. The resulting results/local_traces.json contains a successful confirmation and an intentionally malformed graph state. These local traces are separate from LangSmith traces.

## Scope and limitations

This is a text simulation. It does not place calls, transcribe audio or integrate with a telephony provider. The offline extractor uses deterministic rules for labeled fields and common free-text English and Hindi sentences. It recognizes a limited set of appliances, faults, landmarks and explicit times. Unclear or unsupported details are left empty for human review. The FAQ uses local token embeddings and a small curated knowledge base. The decision rules are intentionally conservative when a slot is unclear or unavailable. A human must resolve escalations. Database and LangSmith integrations require the corresponding services and credentials.

The demo is a guided walkthrough of the simulation. Run the dashboard and tests to reproduce the local behavior.

## Free-text examples

Use the dashboard or the following JSON event with `main.py --event`.

    {"visit_id": 1, "key": "1", "message": "My fridge not cooling, near Main Gate, at 9 am"}

The English example confirms visit 1. A Hindi example for visit 10 is
`फ्रिज ठंडा नहीं कर रहा है, मुख्य गेट के पास, शाम ४ बजे`.
The examples and ambiguous-time checks are covered by `test_free_text.py`.
Actual graph outputs are saved in `results/free_text_examples.json`.

## Live Gemini verification

The live check used `gemini-3.5-flash-lite` with fictional, unlabelled English
and Hindi messages. Both confirmations produced the expected problem,
landmark and time. Inputs and outputs are in
`results/gemini_live_results.json`. The successful LangSmith run includes the
model call. The failed run deliberately passes an incomplete graph state to
demonstrate error tracing. It is not a model failure.

The normal test suite runs offline. To repeat the live check, run
`python evaluate_gemini.py` and enter the two keys at the hidden prompts.
The LangSmith SDK version used for the check may print deprecation warnings
for run retrieval. These warnings do not indicate a failed check.
