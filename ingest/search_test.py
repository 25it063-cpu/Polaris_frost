
import chromadb
import ollama

client = chromadb.PersistentClient(path="data/index")
collection = client.get_collection(name="polar_documents")

question = "What safety precautions should field teams follow in Antarctica?"

# Generate query embedding locally
response = ollama.embed(
    model="qwen3-embedding:0.6b",
    input=question
)

# Search ChromaDB
results = collection.query(
    query_embeddings=response["embeddings"],
    n_results=3
)

print("\n--- DOCUMENT SEARCH RESULTS ---")

for i, document in enumerate(results["documents"][0]):
    metadata = results["metadatas"][0][i]

    print(f"\nResult {i + 1}")
    print("Document:", metadata["doc"])
    print("Country:", metadata["country"])
    print("Page:", metadata["page"])
    print("Relevant passage:", document[:500])
    print("-" * 50)
