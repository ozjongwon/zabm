"""PDF fixture writers shared across test modules.

Canonical home for the duplicated PDF fixture writers described in issue #15.
Tests import from here directly (rather than through conftest) so that pyright
can resolve symbol types across the `tests` namespace package.
"""

from __future__ import annotations

from pathlib import Path


def pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_fixture_pdf(path: Path, lines: list[str]) -> None:
    commands = [f"({pdf_escape(line)}) Tj 0 -18 Td" for line in lines]
    stream = f"BT /F1 10 Tf 72 720 Td {' '.join(commands)} ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        (
            b"<< /Type /Page /Parent 2 0 R "
            b"/Resources << /Font << /F1 4 0 R >> >> "
            b"/MediaBox [0 0 612 792] /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream",
    ]

    document = bytearray(b"%PDF-1.3\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(document))
        document.extend(f"{number} 0 obj\n".encode())
        document.extend(body)
        document.extend(b"\nendobj\n")

    xref_offset = len(document)
    document.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    document.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        document.extend(f"{offset:010d} 00000 n \n".encode())
    document.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode()
    )
    path.write_bytes(document)


def _positioned_text_stream(
    positioned_lines: list[tuple[int, int, int, str]],
) -> bytes:
    commands: list[str] = []
    for x, y, font_size, text in positioned_lines:
        font_name = "F2" if font_size >= 12 else "F1"
        commands.append(f"1 0 0 1 {x} {y} Tm /{font_name} {font_size} Tf ({pdf_escape(text)}) Tj")
    stream = f"BT {' '.join(commands)} ET".encode()
    return f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"


def write_pdf_stream(path: Path, stream: bytes) -> None:
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        (
            b"<< /Type /Page /Parent 2 0 R "
            b"/Resources << /Font << /F1 4 0 R >> >> "
            b"/MediaBox [0 0 612 792] /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream",
    ]
    write_pdf_objects(path, objects)


def write_pdf_objects(path: Path, objects: list[bytes]) -> None:
    document = bytearray(b"%PDF-1.3\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(document))
        document.extend(f"{number} 0 obj\n".encode())
        document.extend(body)
        document.extend(b"\nendobj\n")

    xref_offset = len(document)
    document.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    document.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        document.extend(f"{offset:010d} 00000 n \n".encode())
    document.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode()
    )
    path.write_bytes(document)


def write_split_step_fixture_pdf(path: Path, lines: list[str]) -> None:
    del lines
    positioned_lines = [
        (72, 720, "Trail Post spring replacement"),
        (48, 690, "1"),
        (66, 690, "Remove the spring cap."),
        (48, 660, "2"),
        (66, 660, "Replace the spring."),
        (
            72,
            625,
            "This concludes the Trail Post spring replacement procedure.",
        ),
        (72, 600, "The system must be bled after installation."),
        (72, 580, "Proceed to Remote System Bleed."),
        (72, 560, "Proceed to Remote System Bleed."),
    ]
    commands = [f"1 0 0 1 {x} {y} Tm ({pdf_escape(text)}) Tj" for x, y, text in positioned_lines]
    stream = f"BT /F1 10 Tf {' '.join(commands)} ET".encode()
    write_pdf_stream(path, stream)


def write_continued_split_step_fixture_pdf(path: Path, lines: list[str]) -> None:
    del lines
    first_page = _positioned_text_stream(
        [
            (72, 720, 10, "Trail Post spring replacement"),
            (48, 690, 10, "1"),
            (66, 696, 10, "Remove the spring cap."),
        ]
    )
    second_page = _positioned_text_stream(
        [
            (48, 720, 10, "2"),
            (66, 726, 10, "Replace the spring."),
            (
                72,
                690,
                12,
                "This concludes the Trail Post spring replacement procedure for the",
            ),
            (72, 675, 12, "Test Bicycle Manual"),
            (
                72,
                650,
                12,
                "The hydraulic system must be bled after installation",
            ),
            (72, 630, 12, "Proceed to Final Adjustment"),
        ]
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 2 /Kids [3 0 R 7 0 R] >>",
        (
            b"<< /Type /Page /Parent 2 0 R "
            b"/Resources << /Font << /F1 4 0 R /F2 6 0 R >> >> "
            b"/MediaBox [0 0 612 792] /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        first_page,
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
        (
            b"<< /Type /Page /Parent 2 0 R "
            b"/Resources << /Font << /F1 4 0 R /F2 6 0 R >> >> "
            b"/MediaBox [0 0 612 792] /Contents 8 0 R >>"
        ),
        second_page,
    ]
    write_pdf_objects(path, objects)


def write_wrapped_step_fixture_pdf(path: Path, lines: list[str]) -> None:
    del lines
    content = _positioned_text_stream(
        [
            (72, 720, 10, "Hose Sizing and Remote Installation"),
            (66, 690, 10, "With the seatpost fully extended and at the desired ride"),
            (48, 687, 10, "1"),
            (66, 684, 10, "height in the frame, route the hose."),
            (343, 680, 10, "Reverb Stealth"),
            (170, 655, 10, "NOTICE"),
            (66, 645, 10, "Do not kink the hydraulic hose."),
            (66, 635, 10, "A kink can prevent fluid flow."),
            (
                72,
                600,
                10,
                "This concludes the Hose Sizing and Remote Installation procedure.",
            ),
        ]
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        (
            b"<< /Type /Page /Parent 2 0 R "
            b"/Resources << /Font << /F1 4 0 R >> >> "
            b"/MediaBox [0 0 612 792] /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        content,
    ]
    write_pdf_objects(path, objects)
