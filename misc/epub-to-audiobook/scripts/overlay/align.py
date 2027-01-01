"""Give every book word a start time by matching the book's words to Whisper's word timestamps."""
import bisect, re, sys
from difflib import SequenceMatcher


def align(words, heard):
    """words: [str]; heard: [(word, start, end)]. Return one start time (seconds) per word;
    words Whisper heard differently are interpolated between their matched neighbours."""
    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    a = [(i, norm(w)) for i, w in enumerate(words) if norm(w)]
    b = [(j, norm(w[0])) for j, w in enumerate(heard) if norm(w[0])]
    blocks = SequenceMatcher(None, [x[1] for x in a], [x[1] for x in b], autojunk=False).get_matching_blocks()
    known = {}  # word index -> start time
    for i, j, n in blocks:
        for k in range(n):
            known[a[i + k][0]] = heard[b[j + k][0]][1]
    print(f"matched {len(known)}/{len(words)} words ({100 * len(known) / len(words):.1f}%), "
          f"audio words {len(heard)}")
    idx = sorted(known)
    if len(known) < 0.5 * len(words):
        sys.exit("less than half the book's words matched the audio: wrong EPUB for this audio, or the narration skipped most of it")
    times = []
    for i in range(len(words)):
        if i in known:
            times.append(known[i])
            continue
        p = bisect.bisect_left(idx, i)
        lo, hi = (idx[p - 1] if p else None), (idx[p] if p < len(idx) else None)
        if lo is None:
            times.append(known[hi])
        elif hi is None:
            times.append(known[lo])
        else:
            times.append(known[lo] + (known[hi] - known[lo]) * (i - lo) / (hi - lo))
    assert all(x <= y for x, y in zip(times, times[1:])), "non-monotonic timestamps"
    return times
