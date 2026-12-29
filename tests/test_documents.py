"""PDFs, Office files and pictures of text, through the real command and a scripted model. How each kind is read is tested in the
package, sunholo/documents."""
import os
import zipfile

import pytest

from test_oma import oma  # noqa: F401  (the fixture)


@pytest.fixture
def letter(oma):
    with zipfile.ZipFile(oma.dir / "letter.docx", "w") as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Dear reader</w:t></w:r></w:p></w:body></w:document>')
    return oma.dir / "letter.docx"


def test_a_document_is_made_and_changed_and_undone(oma, letter):
    before = letter.read_bytes()
    calls = [["edit", {"path": "letter.docx", "old": "reader", "new": "writer"}], ["read", {"path": "letter.docx"}],
             ["write", {"path": "new.pptx", "content": "---\ntemplate: bold\n---\n# One\n\n---\n\n# Two"}], ["read", {"path": "new.pptx"}]]
    assert oma([{"tools": calls}, {"say": "ok"}], "hi") == 0, oma.err
    edited, letter_text, made, slides = oma.results()
    assert edited == "edited letter.docx" and "Dear writer" in letter_text and made.startswith("made new.pptx") and "Two" in slides
    assert oma([], "--resume", "/undo") == 0, oma.err
    assert letter.read_bytes() == before and not (oma.dir / "new.pptx").exists()


def test_a_document_is_read_and_not_spoilt(oma, letter):
    before = letter.read_bytes()
    calls = [["read", {"path": "letter.docx"}], ["write", {"path": "letter.docx", "content": "x"}], ["edit", {"path": "letter.docx", "old": "Bob", "new": "x"}]]
    assert oma([{"tools": calls}, {"say": "ok"}], "hi") == 0, oma.err
    read, *refused = oma.results()
    assert "Dear reader" in read and "it is there already" in refused[0] and "could not change letter.docx" in refused[1] and letter.read_bytes() == before


def own_uv(oma):
    """A `uv` that finds one word in any picture, and writes down what it was given."""
    folder = oma.dir / "bin"
    folder.mkdir()
    uv = folder / "uv"
    uv.write_text(f"""#!/bin/sh\nenv > '{oma.dir}/env'\nprintf '{{"ocr":{{"items":[{{"text":"teapot","x":1,"y":2,"w":3,"h":4}}]}}}}'\n""")
    uv.chmod(0o755)
    return str(folder)


def test_a_picture_is_read_without_oma_s_keys(oma):
    (oma.dir / "a.png").write_bytes(b"x")
    path = own_uv(oma) + os.pathsep + os.environ["PATH"]
    assert oma([{"tools": [["read", {"path": "a.png"}]]}, {"say": "ok"}], "hi", PATH=path) == 0, oma.err
    assert "teapot" in oma.results()[0] and "KEY" not in (oma.dir / "env").read_text()


def test_the_setting(oma):
    (oma.dir / "a.png").write_bytes(b"x")
    assert oma([{"tools": [["read", {"path": "a.png"}]]}, {"say": "ok"}], "hi", OMA_OCR="off") == 0, oma.err
    assert "turned off" in oma.results()[0]
    assert oma([{"say": "ok"}], "hi", OMA_OCR="x") == 1 and "there is no OCR x" in oma.err
