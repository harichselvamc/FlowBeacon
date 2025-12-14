<h1>🚦 FlowBeacon</h1>

<p>
<strong>FlowBeacon</strong> is a lightweight, weekend-project prototype for building
<strong>visual chat flows</strong> with a <em>Zoho-style bot interface</em> and a simple
<strong>ticketing system</strong>.
</p>

<p>
The tool is under active development and serves as an experimental framework for
<strong>flow-based conversational automation</strong>.
</p>

<hr/>

<h2>Features</h2>

<ul>
  <li><strong>Visual flow builder</strong> (node-based)</li>
  <li><strong>Zoho-like chat tester</strong></li>
  <li><strong>Live flow tracing</strong> during conversations</li>
  <li><strong>Basic ticket creation</strong> (billing / general)</li>
  <li> <strong>FastAPI backend</strong> with simple in-memory state</li>
</ul>

<hr/>

<h2> Project Structure</h2>

<pre>
FlowBeacon/
├── frontend/
│   ├── flowbuilder.html     → Visual flow editor + tester
│   └── chat_widget.html     → Small floating chat widget
│
├── backend/
│   ├── main.py              → Bot engine (FastAPI)
│   ├── bot_flow.json        → Exported flow definition
│   ├── state_store.py       → User session memory
│   └── ticket_store.py      → Simple ticketing utility
</pre>

<hr/>

<h2> Getting Started</h2>

<h3>Backend</h3>

<pre>
pip install -r requirements.txt
uvicorn main:app --reload
</pre>

<h3>Frontend</h3>

<p>Open directly in your browser:</p>

<ul>
  <li>
    <strong>frontend/flowbuilder.html</strong>  
    <br/>→ Build & test conversational flows
  </li>
  <li>
    <strong>frontend/chat_widget.html</strong>  
    <br/>→ Chat with the bot
  </li>
</ul>

<hr/>

<h2> Project Status</h2>

<p>
 <strong>Early-stage weekend project</strong> — not production-ready.
</p>

<p>
Actively being refined into a cleaner, more capable
<strong>visual flow builder + bot engine</strong>.
</p>

<hr/>

<p align="center">
  <em>FlowBeacon — experiment fast, visualize conversations, iterate freely.</em>
</p>
