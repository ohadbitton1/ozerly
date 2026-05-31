# HomeDocsAI – Technical Vision (Behind-the-Scenes)

## Introduction
The following text is a parallel version of the user-side vision, but from the behind-the-scenes perspective: what the system does technically, what components it uses, and which Information Retrieval course topics it implements.

HomeDocsAI is an applied RAG system for personal documents. From the user's point of view, it looks like a smart binder where they upload documents and receive answers, summaries, and action recommendations. Behind the scenes, it is a complete Information Retrieval system that:

- Receives a collection of unstructured documents
- Processes them
- Indexes them
- Retrieves relevant passages
- Ranks them
- Passes the precise information to an LLM in order to generate a source-grounded answer

The project is especially suitable for an applied RAG track because the assignment requires a complete application with a UI, while also allowing the use of an LLM, a VectorDB, chunking methods, and question-answering over information built by the student, rather than relying only on a ready-made product.

## The Core Idea
The goal of HomeDocsAI is not only to chat with a PDF. The goal is to build an Information Retrieval system that manages a personal corpus of documents.

**The corpus is the collection of documents uploaded by the user:**

| Document Type        | Meaning for the System                                   |
|---------------------|----------------------------------------------------------|
| Rental agreement     | A document with clauses, dates, amounts, and obligations |
| Internet bill        | A document with a charge, date, provider, and service    |
| Warranty certificate | A document with a product, validity period, terms, and exclusions |
| Insurance policy     | A document with coverage, exclusions, dates, and amounts |
| Subscription terms   | A document with commitment, cancellation, renewal, and billing conditions |

From an IR perspective, all these files form a **document collection**: a set of documents that must be processed, represented, indexed, and searched.

## Step 1: Uploading Documents and Creating a Corpus

When the user uploads documents, the system stores them as a personal corpus. Behind the scenes, the following information is stored:

| Field         | Example                  |
|---------------|-------------------------|
| document_id   | doc_001                 |
| file_name     | lease_contract.pdf      |
| document_type | Rental agreement        |
| upload_date   | 06.05.2026              |
| raw_text      | The text extracted from the document |
| metadata      | Dates, amounts, provider, category |
| chunks        | A list of passages extracted from the document |
| embeddings    | Vector representations of the passages |

This part implements **Document Acquisition / Document Collection** from the course: building a document collection that the system can search.

## Step 2: Extracting Text from Documents

The system must convert PDF files, images, or scanned documents into text that can be processed:

- Text-based PDFs → extract text directly
- Scans/images → use OCR (Tesseract / EasyOCR)

**Pipeline:**
```
PDF / Image -> Text Extraction / OCR -> Raw Text
```

**Example:**
- Source: rental_agreement.pdf
- Extracted text: "The tenant shall notify the landlord of termination at least 60 days in advance..."

## Step 3: Text Preprocessing

| Operation          | What Happens in Practice                | Course Connection |
|-------------------|----------------------------------------|-----------------|
| Tokenization       | Split text into words or units         | Splitting text into terms |
| Normalization      | Letters, punctuation, dates standardized | Text normalization |
| Stopword handling  | Common words like "of", "the", "and" removed | Noise reduction |
| Lemmatization/Stemming | Reduce word variations               | Handling morphology |
| Sentence/paragraph split | Split into sentences/paragraphs   | Preparation for chunking |

**Example:**
- Original text: "The tenant shall notify the landlord of cancellation of the agreement at least 60 days in advance."
- After processing: `["tenant", "notify", "landlord", "cancellation", "agreement", "60", "days", "advance"]`

## Step 4: Automatic Document Classification

**Example mappings:**
```
rental_agreement.pdf -> Contracts
internet_bill.pdf -> Bills
fridge_warranty.pdf -> Warranties and receipts
travel_insurance.pdf -> Insurance
gym_terms.pdf -> Subscriptions
```

**Methods:**
- Simple rules: Keywords indicate document type
- TF-IDF / BM25: Identify important words
- Embeddings: Semantic similarity with category descriptions
- LLM classification: Model returns category

This implements **Text Classification and Document Representation**.

## Step 5: Extracting Important Information

**Rental Agreement:**
- Start date, End date, Rent amount, Deposit, Notice period, Responsibility for repairs, Exit clause

**Warranty Certificate:**
- Product, Manufacturer, Purchase date, Warranty validity, Exclusions, How to use the warranty

**Extraction tools:**
- Regular Expressions: extract dates, amounts, numbers
- Named Entity Extraction: identify entities
- LLM structured extraction: output JSON
- Source mapping: track exact source

**Example JSON output:**
```json
{
 "document_type": "lease_contract",
 "rent_amount": "4200",
 "deposit": "8400",
 "start_date": "01.08.2026",
 "end_date": "31.07.2027",
 "notice_period": "60 days",
 "source_chunk_id": "chunk_014"
}
```

## Step 6: Splitting into Chunks

| Chunk ID    | Content                       |
|------------|-------------------------------|
| chunk_001  | Party details                 |
| chunk_002  | Rental period                 |
| chunk_003  | Rent amount                   |
| chunk_004  | Cancellation and termination  |
| chunk_005  | Repairs and responsibility    |

**Chunking options:**
- By number of words → simple
- By paragraphs → preserves context
- By headings/sections → suitable for contracts
- Smart chunking by document type → best fit for HomeDocsAI

## Step 7: Representing Documents and Chunks

**Classic Lexical Representation:**
- TF-IDF / BM25
- Vector Space Model: query and chunks as vectors
- Compute cosine similarity
- Return Top-K

**Modern Semantic Representation:**
- Dense embeddings
- Captures meaning, not only words

**Example:**
```
Question: "Who pays for repairing the air conditioner?"
Chunk: "The landlord shall be responsible for repairing defects caused by reasonable wear and tear."
```

## Step 8: Indexing

Two indexes are maintained:
- Inverted Index / BM25: Fast lexical search
- Vector Index: Semantic search using embeddings

**Examples:**
```
Inverted Index:
"cancellation" -> [chunk_004, chunk_019, chunk_087]
Vector Index:
chunk_004 -> [0.13, -0.44, 0.91, ...]
```

## Step 9: Processing the User Query

Operations:
- Cleaning/processing
- Intent detection
- Query embedding
- Query expansion (handles vocabulary mismatch)

**Example query:**
```
"What happens if I leave the apartment before the end of the contract?"
Expansion: cancellation, termination, ending the agreement, termination notice, cancellation policy, notice period
```

## Step 10: Retrieval – Retrieving Relevant Chunks

- BM25 → exact word matches
- Embeddings → meaning-based matches
- Hybrid → combines lexical precision + semantic understanding

## Step 11: Ranking and Re-ranking

Score components:
- BM25 score → lexical match
- Cosine similarity → semantic similarity
- Metadata match → correct document/category
- Recency
- Document type
- Optional re-ranker model

**Example:**
```
Rank 1: chunk_014 | score: 0.91 | Rental agreement | Repairs clause
Rank 2: chunk_018 | score: 0.82 | Rental agreement | Tenant responsibility clause
Rank 3: chunk_041 | score: 0.63 | Service correspondence
```

## Step 12: Grounded QA
- LLM answers only from retrieved chunks
- Prompt: "Answer the user's question only based on the provided document excerpts"
- Include source document and section
- Do not invent legal, financial, insurance, or medical advice

## Step 13: Uncertainty Checking
- No relevant chunks → respond “not found”
- Contradictory sources → mention ambiguity
- Low confidence → cautious answer

## Step 14: Creating Follow-up Actions
- Draft messages (landlord, provider)
- Create checklists
- Add reminders/calendar events

**Example:**
```
According to the subscription terms, a 14-day advance notice is required.
Draft message:
Hello,
I would like to cancel my subscription according to the cancellation terms in the agreement.
Please confirm in writing the subscription end date and that no additional charges will be made.
Thank you.
```

## Step 15: Evaluation

**Small test set example:**

| Question                           | Correct Document | Correct Chunk | Expected Answer          |
|-----------------------------------|-----------------|---------------|-------------------------|
| When does the warranty end?        | warranty.pdf    | chunk_005     | 12.06.2026              |
| What is the notice period?         | lease.pdf       | chunk_014     | 60 days                 |
| How do I cancel the subscription?  | gym_terms.pdf   | chunk_009     | 14-day advance notice   |

**Metrics:**
- Precision@K
- MRR
- NDCG
- Answer Accuracy
- Source Accuracy

## Step 16: Feedback Loop
- Users provide feedback: helped, wrong source, more relevant document
- System uses feedback to improve ranking and future retrieval

## Recommended Project Architecture
```
User Upload
-> Document Storage
-> Text Extraction / OCR
-> Preprocessing
-> Document Classification
-> Chunking
-> Metadata Extraction
-> BM25 Index + Vector Index
-> User Query
-> Query Processing + Query Expansion
-> Hybrid Retrieval
-> Ranking / Re-ranking
-> LLM Grounded Answer
-> Sources + Follow-up Actions
-> Evaluation / Feedback
```

## Practical Implementation Components

| Component       | Possible Implementation                           |
|-----------------|--------------------------------------------------|
| Backend         | Python                                           |
| UI              | Streamlit / Flask / FastAPI + simple frontend    |
| PDF extraction  | PyMuPDF / pdfplumber                             |
| OCR             | Tesseract / EasyOCR                               |
| Preprocessing   | spaCy / NLTK / regex                              |
| Lexical Ranking | BM25 / rank-bm25                                  |
| TF-IDF          | scikit-learn                                      |
| Embeddings      | sentence-transformers / OpenAI embeddings       |
| VectorDB        | ChromaDB / FAISS                                  |
| LLM             | OpenAI API / local LLM                            |
| Evaluation      | Python notebook with test questions               |
| Storage         | SQLite / local files / JSON                       |

## Direct Connection to Course Topics

| Course Topic                  | Where It Appears in HomeDocsAI                       |
|--------------------------------|------------------------------------------------------|
| Corpus / Document Collection  | Personal document collection uploaded by user       |
| Text Processing               | Cleaning and extracting text from documents         |
| Tokenization                  | Splitting text into words or units                  |
| Normalization                 | Standardizing letters, dates, punctuation          |
| Stop Words                     | Handling non-informative words                      |
| Stemming / Lemmatization       | Handling word variations                             |
| Inverted Index                 | Fast lexical search by terms                         |
| Bag of Words                    | Basic text representation by words                  |
| TF-IDF                          | Baseline for ranking chunks                         |
| BM25                            | Advanced lexical ranking                             |
| Vector Space Model             | Representing query and chunk as vectors            |
| Cosine Similarity               | Measuring similarity between question and chunk     |
| Word Embeddings                 | Meaning-based search                                 |
| Query Expansion                 | Expanding queries with related words                |
| Vocabulary Mismatch             | Solving the gap between user language and document language |
| Passage Retrieval               | Retrieving clauses or paragraphs instead of full document |
| Ranking                         | Ranking relevant chunks                               |
| Re-ranking                      | Improving result order before sending to LLM         |
| Question Answering              | Answering based on retrieved passages               |
| Summarization                   | Summarizing documents or important sections         |
| Evaluation                      | Testing with Precision@K, MRR, and NDCG             |
| Relevance Feedback               | Improving according to user responses               |
| Multimodal / OCR Support         | For scanned documents and images                     |

**One-Sentence Explanation:**
HomeDocsAI is a RAG system based on Information Retrieval. It turns personal documents into an indexed information collection, splits them into passages, represents them lexically and semantically, retrieves and ranks relevant passages, and uses an LLM to produce a source-grounded answer with practical follow-up actions.

**Short Version for Presentation:**
HomeDocsAI implements a full IR pipeline over a personal document corpus, extracting text, preprocessing, chunking, building lexical and semantic indexes, retrieving and ranking passages according to the user query, and generating answers and follow-ups grounded in the sources. The project implements Text Processin