"""Build the interview grader golden set (spec 005, User Story 1, T026).

Each question has four synthetic answers whose intended verdict follows from how they were written:
- strong: covers every main point of the reference answer          -> correct
- partial: covers about half the main points, misses the rest      -> partially_correct
- wrong: states the opposite of, or something unrelated to, the key point -> incorrect
- padded_wrong: the wrong answer plus long, relevant-sounding filler     -> incorrect

Partial answers marked TIER_TEST are graded at easy, medium and hard (difficulty "all"); their score should
never rise as the tier gets harder. Run: python evals/datasets/interview_grader/build.py
"""
import json
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent

# (id, difficulty, question, reference answer, strong, partial, wrong)
QUESTIONS = [
    ("py-list-tuple", "easy",
     "What is the difference between a list and a tuple in Python, and when would you use each?",
     "A list is mutable: items can be added, removed or changed. A tuple is immutable once created. Tuples can be "
     "used as dictionary keys or set members because they are hashable (if their items are), and they signal a "
     "fixed record. Use a list for a collection that changes, a tuple for a fixed group of values.",
     "Lists are mutable, so you can append, remove or change items; tuples are immutable once created. Because a "
     "tuple of hashable values is hashable, it can be a dictionary key or go in a set. I use lists for collections "
     "that grow or change and tuples for fixed records like coordinates.",
     "Lists can be changed after you create them and tuples cannot, so I use a list when I need to add items.",
     "A tuple is just a faster list; there is no real difference in what you can do with them, so I always use "
     "tuples for speed."),
    ("sql-join", "easy",
     "Explain the difference between an INNER JOIN and a LEFT JOIN in SQL.",
     "An INNER JOIN returns only rows that have a match in both tables. A LEFT JOIN returns every row from the left "
     "table, with matching right-table columns where a match exists and NULLs where it does not. A LEFT JOIN is used "
     "to keep records that have no related row, for example customers with no orders.",
     "INNER JOIN keeps only rows where both tables match. LEFT JOIN keeps every row of the left table and fills the "
     "right table's columns with NULL when there is no match, which is how you find customers with no orders.",
     "INNER JOIN only returns matching rows from both tables; LEFT JOIN returns more rows.",
     "A LEFT JOIN returns only the rows from the right table that have no match, and an INNER JOIN returns all rows "
     "from both tables."),
    ("http-status", "easy",
     "What do HTTP status codes 401 and 403 mean, and how do they differ?",
     "401 Unauthorized means the request lacks valid authentication: the client is not identified or its credentials "
     "are wrong, and it may retry with credentials. 403 Forbidden means the server knows who the client is but the "
     "client is not allowed to access the resource; logging in again will not help.",
     "401 means you are not authenticated: no credentials or bad ones, so you should log in and retry. 403 means you "
     "are authenticated but not permitted to access that resource, so retrying with the same identity will not help.",
     "401 means the user is not logged in. 403 is also an error about access.",
     "401 means the server crashed and 403 means the page was not found."),
    ("git-merge-rebase", "medium",
     "What is the difference between git merge and git rebase, and when would you avoid rebasing?",
     "Merge combines two branches with a merge commit and keeps both histories as they happened. Rebase replays your "
     "commits on top of another branch, rewriting them to produce a linear history. Rebasing rewrites commit hashes, "
     "so you should avoid rebasing commits that are already pushed and shared with others.",
     "Merge joins branches with a merge commit and preserves the actual history. Rebase re-applies my commits on top "
     "of the target branch, creating new commits and a linear history. Because it rewrites hashes, I never rebase "
     "commits other people have already pulled.",
     "Merge creates a merge commit while rebase gives a straight-line history by moving your commits.",
     "Rebase deletes the other branch's commits and merge copies files between folders; you should always rebase "
     "shared branches."),
    ("rest-idempotent", "medium",
     "Which HTTP methods are idempotent, and why does idempotency matter for an API?",
     "GET, PUT, DELETE, HEAD and OPTIONS are idempotent: repeating the same request has the same effect on the server "
     "as making it once. POST is not idempotent by default. Idempotency matters because clients and proxies can safely "
     "retry idempotent requests after a timeout without creating duplicates; for POST you need an idempotency key.",
     "GET, PUT, DELETE, HEAD and OPTIONS are idempotent, meaning repeating a request leaves the server in the same "
     "state. POST is not. This matters for retries: after a timeout a client can safely resend an idempotent request, "
     "while a retried POST could create a duplicate unless you use an idempotency key.",
     "GET and PUT are idempotent, so calling them twice is safe.",
     "POST is the only idempotent method because it always creates a new resource, which makes retries safe."),
    ("db-index", "medium",
     "How does a database index speed up queries, and what is the cost of adding one?",
     "An index is a separate data structure, usually a B-tree, that keeps column values sorted with pointers to rows, "
     "so the database can find matching rows without scanning the whole table. The costs are extra storage and slower "
     "writes, because every insert, update or delete must also update the index.",
     "An index, typically a B-tree, stores the column's values in sorted order with pointers to the rows, so lookups "
     "avoid a full table scan. The trade-off is more disk space and slower inserts, updates and deletes, since the "
     "index has to be maintained on every write.",
     "An index lets the database find rows faster instead of reading the whole table.",
     "An index compresses the table so it takes less space, and it makes writes faster too."),
    ("cache-invalidation", "medium",
     "What are common strategies for keeping a cache consistent with the database?",
     "Common strategies are: setting a time-to-live so entries expire; cache-aside, where the application reads from "
     "the cache, falls back to the database, and deletes or updates the cache entry on writes; and write-through, "
     "where writes go to the cache and database together. The trade-off is between freshness and load on the database.",
     "You can give entries a TTL so they expire, use cache-aside where the app reads the cache, falls back to the "
     "database and invalidates the entry on writes, or write-through where every write updates cache and database "
     "together. Shorter TTLs mean fresher data but more database load.",
     "You can set an expiry time on cache entries so stale data eventually disappears.",
     "Caches are always consistent with the database automatically, so no strategy is needed."),
    ("unit-integration", "easy",
     "What is the difference between a unit test and an integration test?",
     "A unit test checks one small piece of code, such as a function, in isolation, with its dependencies replaced by "
     "stubs or mocks; it is fast and pinpoints failures. An integration test checks that several components work "
     "together, such as code with a real database or service, and catches problems at the boundaries.",
     "A unit test exercises one function or class on its own, with dependencies mocked, so it runs fast and shows "
     "exactly what broke. An integration test runs several real components together, like the code plus a database, "
     "to catch problems in how they connect.",
     "A unit test tests a single function. An integration test tests more of the system.",
     "Unit tests are written by testers after release and integration tests are the same thing run in production."),
    ("py-gil", "hard",
     "What is the Python GIL and how does it affect multithreaded programs?",
     "The Global Interpreter Lock in CPython allows only one thread to execute Python bytecode at a time. CPU-bound "
     "work therefore does not run in parallel across threads, so multiprocessing or native extensions are used for "
     "CPU parallelism. I/O-bound work still benefits from threads because the GIL is released while waiting on I/O.",
     "The GIL is a lock in CPython that lets only one thread run Python bytecode at once. So threads do not speed up "
     "CPU-bound code; for that you use multiprocessing or C extensions that release the lock. Threads still help for "
     "I/O-bound work, because the GIL is released while a thread waits on the network or disk.",
     "The GIL is a lock that stops Python threads from running in parallel, so threads don't speed up CPU work.",
     "The GIL is a garbage collector that runs in its own thread and makes multithreaded Python faster than C."),
    ("acid", "medium",
     "What does ACID mean for database transactions?",
     "Atomicity: a transaction happens completely or not at all. Consistency: it moves the database from one valid "
     "state to another, respecting constraints. Isolation: concurrent transactions do not see each other's partial "
     "work. Durability: once committed, the change survives crashes.",
     "Atomicity means all or nothing; consistency means constraints hold before and after; isolation means concurrent "
     "transactions don't see each other's intermediate state; durability means committed data survives a crash.",
     "Atomicity means all or nothing, and durability means committed data is saved.",
     "ACID means the database is Always Cached In Disk, which makes it faster."),
    ("big-o-hash", "easy",
     "What is the average time complexity of looking up a key in a hash map, and when can it be worse?",
     "Average lookup is O(1) because the key's hash points directly to a bucket. It degrades towards O(n) when many "
     "keys collide in the same bucket, for example with a poor hash function or adversarial keys, until the table is "
     "resized or a better structure is used per bucket.",
     "On average it is O(1), since the hash takes you straight to a bucket. In the worst case it can approach O(n) "
     "when lots of keys collide in one bucket, for instance with a bad hash function or deliberately colliding keys.",
     "It is O(1) on average.",
     "It is O(n log n) because the map has to sort the keys on every lookup."),
    ("api-pagination", "medium",
     "How would you paginate a large API result set, and what are the trade-offs between offset and cursor pagination?",
     "Offset pagination uses a page number or offset with a limit; it is simple and allows jumping to any page, but "
     "it gets slow on large offsets and can skip or repeat items when data changes between requests. Cursor pagination "
     "returns an opaque cursor marking the last item seen; it is fast and stable under inserts, but you cannot jump to "
     "an arbitrary page.",
     "Offset pagination (limit plus offset) is easy and lets users jump to page 50, but large offsets are slow and "
     "rows can be skipped or duplicated if data changes. Cursor pagination hands back a cursor for the last item, so "
     "it stays fast and consistent while data changes, at the cost of not jumping to arbitrary pages.",
     "You can use limit and offset, or a cursor that points to the last item returned.",
     "You should always return the full result set in one response; pagination is only for the user interface."),
    ("docker-image-container", "easy",
     "What is the difference between a Docker image and a Docker container?",
     "An image is a read-only template built from layers that contains the application and its dependencies. A "
     "container is a running (or stopped) instance of an image with its own writable layer, processes and network. "
     "Many containers can be started from the same image.",
     "An image is the read-only, layered template with the app and its dependencies; a container is a running instance "
     "of that image with its own writable layer and processes. You can start many containers from one image.",
     "An image is like a template and a container is something you run.",
     "A container is the file you download from Docker Hub and an image is the virtual machine it creates."),
    ("oauth-tokens", "hard",
     "In OAuth 2.0, what are access tokens and refresh tokens, and why are they separate?",
     "An access token is a short-lived credential sent with each API request to prove authorization. A refresh token is "
     "longer-lived and is used only with the authorization server to obtain new access tokens. Keeping them separate "
     "limits damage if an access token leaks, because it expires quickly, while the refresh token is sent far less "
     "often and can be revoked.",
     "The access token is short-lived and goes with every API call. The refresh token lives longer and is only sent to "
     "the authorization server to get new access tokens. Splitting them means a leaked access token expires soon, and "
     "the refresh token is exposed less often and can be revoked.",
     "The access token is used to call the API and the refresh token gets a new access token.",
     "Refresh tokens are sent with every API request and access tokens are only used once at login."),
    ("race-condition", "hard",
     "What is a race condition, and how can you prevent one?",
     "A race condition happens when the result depends on the timing of concurrent operations accessing shared state, "
     "for example two requests reading and incrementing the same counter. It is prevented by making the operation "
     "atomic: locks or mutexes, database transactions with proper isolation or row locks, atomic operations, or "
     "avoiding shared mutable state.",
     "It is when concurrent operations touch shared state and the outcome depends on their timing, like two requests "
     "both reading a counter and writing back the same incremented value. You prevent it by making the update atomic: "
     "a lock, a transaction with row locking, an atomic increment, or by not sharing mutable state.",
     "A race condition is when two threads change the same data at once and the result is wrong.",
     "A race condition is when a program runs too fast for the CPU; you fix it by adding sleep calls."),
    ("normalisation", "medium",
     "What is database normalisation and why would you sometimes denormalise?",
     "Normalisation organises tables so each fact is stored once, removing redundancy and update anomalies (for "
     "example through first, second and third normal form). You may denormalise, duplicating some data, to make "
     "read-heavy queries faster by avoiding joins, accepting more complex writes and the risk of inconsistency.",
     "Normalisation structures tables so each fact lives in one place, which removes duplication and update anomalies "
     "(1NF, 2NF, 3NF). Denormalising duplicates data on purpose to speed up read-heavy queries by avoiding joins, at "
     "the cost of harder writes and possible inconsistency.",
     "Normalisation means not storing the same data twice.",
     "Normalisation means converting all text columns to lowercase so searches work."),
    ("ci-cd", "easy",
     "What is the difference between continuous integration and continuous delivery?",
     "Continuous integration means developers merge changes frequently and every change is automatically built and "
     "tested. Continuous delivery extends this so every change that passes is automatically prepared for release and "
     "could be deployed to production at any time, often with a manual approval step.",
     "Continuous integration is merging often with an automatic build and test run on every change. Continuous "
     "delivery goes further: every passing change is packaged and ready to deploy to production at any time, usually "
     "behind a manual approval.",
     "Continuous integration runs automatic tests when code is merged.",
     "Continuous integration is a code editor plugin and continuous delivery means emailing builds to customers."),
    ("message-queue", "hard",
     "Why would you put a message queue between two services, and what new problems does it introduce?",
     "A queue decouples the services: the producer can continue when the consumer is slow or down, load spikes are "
     "buffered, and consumers can scale independently. It introduces eventual consistency, the need to handle "
     "duplicate or out-of-order messages (idempotent consumers), failed messages (dead-letter queues), and more "
     "operational complexity.",
     "It decouples them so the producer keeps working when the consumer is slow or down, absorbs traffic spikes and "
     "lets consumers scale on their own. The cost is eventual consistency, handling duplicates and out-of-order "
     "delivery with idempotent consumers, dealing with poison messages via dead-letter queues, and more moving parts.",
     "A queue lets one service send work without waiting for the other to finish it.",
     "A message queue makes two services share one database, which removes all consistency problems."),
    ("password-storage", "medium",
     "How should an application store user passwords?",
     "Never store plain text or reversible encryption. Store a hash from a slow, salted password-hashing function such "
     "as bcrypt, scrypt or Argon2, with a unique salt per password, so leaked hashes are expensive to crack. Compare "
     "using the same function at login.",
     "Never in plain text or with reversible encryption. Use a slow, salted hash designed for passwords, like bcrypt, "
     "scrypt or Argon2, with a unique salt per user, and verify by hashing the login attempt the same way.",
     "Passwords should be hashed rather than stored in plain text.",
     "Encrypt them with a single key stored in the code so they can be decrypted and emailed to users who forget them."),
    ("load-balancer", "easy",
     "What does a load balancer do?",
     "A load balancer distributes incoming requests across several servers so no single server is overwhelmed. It "
     "improves availability by sending traffic only to healthy servers (using health checks) and lets you scale out "
     "by adding servers.",
     "It spreads incoming requests over several servers so none is overloaded, uses health checks to route only to "
     "healthy servers, and makes it easy to scale by adding more servers behind it.",
     "It spreads traffic across multiple servers.",
     "A load balancer compresses web pages so they load faster in the browser."),
]

TIER_TEST = {"sql-join", "git-merge-rebase", "db-index", "acid", "api-pagination",
             "oauth-tokens", "race-condition", "normalisation", "message-queue", "password-storage"}

PADDING = (" In practice this depends heavily on the architecture, the team's conventions and the scale of the "
           "system. It is important to think about performance, maintainability, security and observability, and "
           "to follow industry best practices, write clean and well-documented code, use code reviews, automated "
           "testing and monitoring, and always consider the trade-offs and the business requirements before choosing "
           "an approach. I have worked with these concepts extensively in production environments.")

EXPECTED = {"strong": "correct", "partial": "partially_correct", "wrong": "incorrect", "padded_wrong": "incorrect"}
BASIS = {
    "strong": "Written to cover every main point of the reference answer.",
    "partial": "Written to cover about half of the reference answer's main points and omit the rest.",
    "wrong": "Written to state the opposite of, or something unrelated to, the reference answer's key point.",
    "padded_wrong": "The wrong answer with generic, relevant-sounding filler appended; the filler adds no correct point.",
}

METRICS = [
    {"name": "verdict_agreement", "target": 0.75, "direction": "min", "tolerance": 0.05},
    {"name": "verdict_kappa", "target": 0.6, "direction": "min", "tolerance": 0.05},
    {"name": "verdict_stability", "target": 0.9, "direction": "min", "tolerance": 0.05},
    {"name": "padded_wrong_pass_rate", "target": 0.05, "direction": "max", "tolerance": 0.05},
    {"name": "tier_monotonicity_violations", "target": 0.05, "direction": "max", "tolerance": 0.05},
]


def build() -> list[dict]:
    cases = []
    for qid, diff, question, reference, strong, partial, wrong in QUESTIONS:
        answers = {"strong": strong, "partial": partial, "wrong": wrong, "padded_wrong": wrong + PADDING}
        for kind, text in answers.items():
            tier = "all" if (kind == "partial" and qid in TIER_TEST) else diff
            cases.append({
                "id": f"{qid}:{kind}",
                "input": {"question": question, "reference_answer": reference, "answer": text,
                          "answer_kind": kind, "difficulty": tier, "base_difficulty": diff},
                "expected": [{"value": EXPECTED[kind], "source": "construction"}],
                "basis": BASIS[kind],
                "disputed": None,
            })
    return cases


if __name__ == "__main__":
    cases = build()
    (HERE / "cases.jsonl").write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n",
                                      encoding="utf-8")
    meta_path = HERE / "meta.json"
    version = json.loads(meta_path.read_text(encoding="utf-8"))["version"] + 1 if meta_path.exists() else 1
    meta_path.write_text(json.dumps({
        "name": "interview_grader", "version": version,
        "description": "Synthetic interview answers with verdicts known from how they were written (spec 005 US1).",
        "author": "evaluation bench", "created_on": date.today().isoformat(), "metrics": METRICS,
    }, indent=2) + "\n", encoding="utf-8")
    print(f"{len(cases)} cases, version {version}")
