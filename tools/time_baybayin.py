import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from baybayin import to_baybayin  # noqa: E402

words = "magandang umaga sa inyong lahat mabuhay ang wikang filipino bayan".split()
text = " ".join(words * 5)  # 50 words

times = []
for _ in range(200):
    start = time.perf_counter()
    to_baybayin(text)
    times.append((time.perf_counter() - start) * 1000)

times.sort()
print(f"median: {times[100]:.2f} ms")
print(f"95th percentile: {times[189]:.2f} ms")
