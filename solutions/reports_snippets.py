"""solutions/reports_snippets.py — exercise 09 (F7, string concatenation — a micro-optimization).

MEASUREMENT (Python 3.14.10, macOS, a report of N IDs): in the author's runs up to N = 3000 rows `+=`
and `join()` took the same time within the run-to-run noise, because the time goes to Image.open()
and I/O, not to the concatenation. Inside a function CPython can often extend the string in place.
Concatenation turns quadratic, for example, when you hold a second reference to the string being
built, when the accumulator is an attribute or a global, or for `bytes` (04a-cpu-internals.md).
The conclusion of the exercise: the profile shows this is NOT the bottleneck — do not optimize without measuring.

app/reports.py in the base version is already CORRECT (a list of lines + one
`join()` at the end). In exercise 09 the learner deliberately BREAKS this function for
a moment, sees the effect in the profile, and fixes it back. This file shows
BOTH versions, so that both the exercise text and the answer key can refer
to them.
"""

from __future__ import annotations

from PIL import Image


def generate_batch_report_broken(image_ids: list[str], _image_path, ImageNotFoundError) -> str:
    """THE VERSION TO INTRODUCE IN EXERCISE 09 (a deliberate regression, F7).

    Instead of a list + join, string concatenation in a loop: `report += line`.
    Whether this copies the whole prefix on every append depends on CPython's
    in-place optimization (04a-cpu-internals.md); with a local accumulator it
    usually does not, so measure before you conclude — that is the point of
    ★ Bonus B. If the copying does happen, the cost is quadratic (O(n^2)) in
    the number of lines instead of linear, and it shows up in a CPU profile as
    time spent copying memory.

    How to introduce it: in app/reports.py, in `generate_batch_report`, replace:
        lines = [...]
        lines.append(line)
        return "\\n".join(lines)
    with:
        report = "id,format,width,height,size_bytes\\n"
        report += line + "\\n"    # in the loop, for every image
        return report
    """
    report = "id,format,width,height,size_bytes\n"
    for image_id in image_ids:
        try:
            path = _image_path(image_id)
            with Image.open(path) as img:
                fmt = img.format or "?"
                width, height = img.size
            size_bytes = path.stat().st_size
            report += f"{image_id},{fmt},{width},{height},{size_bytes}\n"  # F7: concatenation in a loop
        except ImageNotFoundError:
            report += f"{image_id},ERROR,,,not_found\n"
    return report.rstrip("\n")


def generate_batch_report_fixed(image_ids: list[str], _image_path, ImageNotFoundError) -> str:
    """The FIXED (= original) version — the same logic as app/reports.py.

    A list of lines + one `"\\n".join()` at the end: O(n) joining instead of O(n^2).
    """
    lines = ["id,format,width,height,size_bytes"]
    for image_id in image_ids:
        try:
            path = _image_path(image_id)
            with Image.open(path) as img:
                fmt = img.format or "?"
                width, height = img.size
            size_bytes = path.stat().st_size
            lines.append(f"{image_id},{fmt},{width},{height},{size_bytes}")
        except ImageNotFoundError:
            lines.append(f"{image_id},ERROR,,,not_found")
    return "\n".join(lines)
