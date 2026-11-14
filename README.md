# Fieldnote Health & Fitness Chatbot

Fieldnote is a health and fitness information chatbot powered by a **pretrained Large Language Model (LLM)** and Retrieval-Augmented Generation (RAG). It pairs a lightweight browser-based chat interface with a FastAPI backend, Cloudflare Workers AI, and a curated local health-reference library to deliver grounded, source-cited wellness guidance.

## How the AI Works

Rather than training a custom model from scratch, Fieldnote uses a **pretrained LLM** hosted on Cloudflare Workers AI and steers its behavior at runtime using a **Retrieval-Augmented Generation (RAG)** pipeline:

1. **Context & History Packaging:** When a user sends a message, the frontend sends the prompt along with recent conversation turns to the FastAPI backend (`POST /api/chat`).
2. **Local Reference Retrieval:** Because a general pretrained model does not natively know your specific curated health sources, the backend first searches the local health-reference library to pull guidelines and excerpts relevant to the user's question.
3. **Guardrail & Prompt Assembly:** The backend shapes the pretrained model's output by constructing a structured prompt containing:
   - **System Instructions:** Rules enforcing a supportive tone, source citation, and strict refusal of medical diagnosis or clinical advice.
   - **Retrieved Reference Context:** Relevant excerpts and metadata from the local library to ground the model in verified facts.
   - **Conversation History & User Query:** Recent messages for multi-turn continuity.
4. **Inference via Cloudflare Workers AI:** The assembled prompt is sent securely from the backend to the pretrained model via Cloudflare Workers AI (configurable via `CLOUDFLARE_MODEL`), generating a grounded response with inline or appended citations.