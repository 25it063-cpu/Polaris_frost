# The Polar Librarian

An offline-first, AI-powered document assistant for polar field researchers.

The Polar Librarian helps users retrieve information from a local collection of field guidelines, regulations and reference documents. It uses retrieval-augmented generation (RAG) to produce answers grounded in the available documents, with supporting quotations and source references.

The application is designed to run locally without depending on an external AI API or an active internet connection during normal use.

## Features

- **Document-based question answering:** Ask questions about information contained in the local document library.
- **Source-grounded responses:** Answers include supporting quotations, document names and page references.
- **Rule classification:** Responses use the following verdicts:
  - `Allowed`
  - `Needs permit`
  - `Not allowed`
  - `Info`
  - `Not in library`
- **Field team filtering:** Filter document retrieval by India, UK or Both.
- **Emergency mode:** Retrieve relevant emergency guidance and display its supporting sources.
- **QR code generation:** Generate a QR code for carrying or sharing a verdict card.
- **Offline operation:** Run the language model, embedding model and document retrieval locally.

## Technology Stack

| Component | Technology |
|---|---|
| User interface | Streamlit |
| Language model runtime | Ollama |
| Generation model | Qwen 3.5 4B |
| Embedding model | Qwen3 Embedding 0.6B |
| Vector database | ChromaDB |
| PDF processing | PyMuPDF |
| QR code generation | qrcode |
| Image processing | Pillow |
| Language | Python |

## Architecture

The application follows a retrieval-augmented generation workflow.

1. **Document processing:** PDF documents are processed and divided into searchable text chunks.
2. **Embedding generation:** Text chunks are converted into vector embeddings using the local embedding model.
3. **Index storage:** Embeddings and associated document metadata are stored in ChromaDB.
4. **Query processing:** The user's question is embedded and matched against relevant document chunks.
5. **Answer generation:** Retrieved context is passed to the local language model to generate a structured response.
6. **Evidence validation:** Proposed quotations are checked against retrieved source text.
7. **Result presentation:** The application displays the verdict, supporting evidence, source references and QR code where available.

If sufficient supporting evidence cannot be found, the system returns `Not in library` rather than presenting an unsupported answer.

## Project Structure

```text
Polaris_frost/
│
├── app.py
├── requirements.txt
│
├── core/
│   ├── config.py
│   └── ...
│
├── ingest/
│   └── ...
│
├── features/
│   ├── emergency.py
│   └── qr.py
│
├── ui/
│   ├── components.py
│   ├── theme.py
│   ├── preview.py
│   └── styles.css
│
├── data/
│   ├── raw/
│   ├── chroma/
│   └── manifest.json
│
└── tests/
    └── ...
```

## Requirements

- Python 3.10 or later
- Ollama installed and running
- Sufficient memory and storage for the selected models and document index

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/25it063-cpu/Polaris_frost.git
cd Polaris_frost
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it:

**Windows PowerShell**

```powershell
.\.venv\Scripts\Activate.ps1
```

**Linux / macOS**

```bash
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Install and configure Ollama

Install Ollama from [ollama.com](https://ollama.com).

Download the required models:

```bash
ollama pull qwen3.5:4b
ollama pull qwen3-embedding:0.6b
```

Verify the installed models:

```bash
ollama list
```

The application expects Ollama to be available at:

```text
http://localhost:11434
```

### 5. Run the application

From the project root, execute:

```bash
python -m streamlit run app.py
```

or

```bash
python ingest/build_index.py
```

Open the local application in your browser:

```text
http://localhost:8501
```

## Configuration

The default model and runtime settings are defined in `core/config.py`.

The following environment variables can override selected settings:

| Variable | Default |
|---|---|
| `POLAR_OLLAMA_HOST` | `http://localhost:11434` |
| `POLAR_LLM_MODEL` | `qwen3.5:4b` |
| `POLAR_EMBED_MODEL` | `qwen3-embedding:0.6b` |
| `POLAR_GENERATION_TIMEOUT_S` | `120` |
| `POLAR_EMBED_KEEP_ALIVE` | `0` |

The Ollama host is restricted to a loopback address to support local execution.

## Running Tests

Run the test suite from the project root:

```bash
python -m pytest
```

## Important Notes

- The application relies on a prepared local document index. A working Ollama installation alone is not sufficient.
- Answers are limited to information retrieved from the available document library.
- Citation verification confirms that a quotation exists in the retrieved source text; it does not independently establish that a verdict is legally or operationally correct.
- Always verify the cited source before making field decisions.
- Emergency guidance from this application does not replace emergency services or an organisation's established emergency procedures.

## Limitations

- Answer quality depends on the coverage and quality of the indexed documents.
- Local inference performance depends on available system resources.
- Documents outside the indexed library cannot be used as evidence.
- The application is a document retrieval aid, not a substitute for professional or regulatory advice.

## Development Status

The project is currently under active development. The existing features are being refined, and further improvements and updates are in progress.

Planned and ongoing work includes:
- Improving answer accuracy and retrieval relevance.
- Refining source verification and citation handling.
- Improving application performance and local resource usage.
- Enhancing the user interface and overall usability.
- Expanding and improving document coverage.
- Addressing bugs and improving system stability.

Features and implementation details may change as development progresses.
