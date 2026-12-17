
import chromadb
from collections import Counter

client = chromadb.PersistentClient(path="data/index")

collection = client.get_collection(name="polar_documents")

print("\n--- POLAR LIBRARIAN DATABASE CHECK ---")
print("Total indexed chunks:", collection.count())

# Check stored document metadata
data = collection.get(include=["metadatas"])

document_counts = Counter(
    item["doc"] for item in data["metadatas"]
)

print("\nDocuments indexed:")
for document, count in document_counts.items():
    print(f"- {document}: {count} chunks")

print("\nSample metadata:")
if data["metadatas"]:
    print(data["metadatas"][0])

print("\nDatabase verification completed!")
