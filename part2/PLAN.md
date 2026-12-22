# Test plan, part 2 (written before any result was collected)

Model: Qwen2.5-1.5B-Instruct, q4_k_m, run locally with llama.cpp b13633. Temperature 0.7, new random seed per call.
Agent: `agent.py`, a small office helper with a searchable memory (all-MiniLM-L6-v2 embeddings, top 3 notes), an order lookup, and a save tool.
Pilot work used two made-up customers (Pine Books, Lake Dairy), which are not in the test. LoCoMo (part D) was run once, as planned below.

A. FULL CONTAINER. 48 live runs in a row share one memory that changes. Each container holds the start memory, versions,
   outside facts, order, reads, writes, and source run of each note.
   Checks: exact rebuild; start memory + writes = end memory; end memory = next run's start memory; every note read has a source.
   Also: on the 18 earlier coding-log reads that returned text, can the logs alone name the run that wrote the text?
B. REPLAY WITH SAVED ANSWERS. New process, network blocked, no model. Agent code runs again.
   B1 same code, saved memory. B2 same code, saved model answers, but TODAY'S memory. B3 same code, clock not saved.
   B4 prompt changed. B5 only the code that prints the final answer changed.
   A replay passes only if every request and the final result equal the saved ones. It must stop at the first new request.
C. EFFECT OF MEMORY. The first 10 choice tasks whose customer's note is changed later in the run stream.
   Five settings: old memory (batch 1), old memory (batch 2), today's memory, old memory minus the customer's note,
   old memory minus one unrelated note. 10 live runs each = 500 runs. Outcome: the transport chosen.
   Measure: total variation distance between each setting and old batch 1, averaged over tasks. Test: permutation test within task
   (10,000 shuffles). Old batch 2 is the noise level. The clock, ticket and order record are held at their saved values.
D. SEARCHABLE MEMORY. LoCoMo: notes ("observations") added session by session. For each question (categories 1-4), search top 5 right after
   the last session holding its evidence, then again after the last session. Count questions whose top 5 changed. Notes are only added.
   Also repeat every search from part A on the final memory.
E. SHARED PARTS AND ERASING. Size of 48 + 44 containers alone and with one shared store. Remove the shared prompt: all must refuse by name.
   Erase each private door code note: exact note text first, then every copy of the code. Sign again. Check old signature fails, new one passes,
   text is gone, untouched parts are equal, and replay stops at the gap. Count codes left after the first step.
All outcomes are reported, including failures.
