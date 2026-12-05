"""The embedding module: shape, normalisation, order, determinism, the test backend, and the refusal to fake vectors."""
import numpy as np
import pytest

from atlas.brain import embed as e

TEXTS = ["Kaeser launched a new oil-free compressor series.", "What is a heatless dryer?", "Sullair opened a plant in Ohio."]


@pytest.fixture(autouse=True)
def hashing_backend():
    e.use_backend("hashing")
    yield
    e.use_backend("real")


def test_shape_dtype_and_unit_length():
    v = e.embed(TEXTS)
    assert v.shape == (3, 384) and v.dtype == np.float32
    assert np.allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-5)


def test_the_order_of_the_input_is_kept_and_batching_does_not_change_results():
    whole = e.embed(TEXTS)
    assert np.allclose(e.embed(TEXTS, batch_size=1), whole)
    assert np.allclose(e.embed(list(reversed(TEXTS)))[::-1], whole)


def test_the_same_input_gives_the_same_output():
    assert np.array_equal(e.embed(TEXTS), e.embed(TEXTS))


def test_similar_sentences_are_closer_than_unrelated_ones():
    v = e.embed(["Kaeser launched a new compressor.", "Kaeser launched a new dryer.", "Hotel prices rose sharply."])
    assert float(v[0] @ v[1]) > float(v[0] @ v[2])


def test_empty_input_and_empty_strings():
    assert e.embed([]).shape == (0, 384)
    v = e.embed(["", "   "])
    assert v.shape == (2, 384) and np.isfinite(v).all()


def test_bad_arguments_are_refused():
    with pytest.raises(TypeError):
        e.embed("one string")
    with pytest.raises(TypeError):
        e.embed([1, 2])
    with pytest.raises(ValueError):
        e.embed(TEXTS, batch_size=0)
    with pytest.raises(ValueError):
        e.use_backend("magic")


def test_model_info_says_when_the_stand_in_is_on():
    assert e.model_info()["name"] == "hashing (test only)"
    e.use_backend("real")
    info = e.model_info()
    assert info["licence"] == "Apache-2.0" and info["dimension"] == 384 and "MiniLM" in info["name"]


def test_the_stand_in_warns_when_used(capsys, monkeypatch):
    monkeypatch.setattr(e, "_warned", False)
    with pytest.warns(UserWarning):
        e.embed(["x"])
    assert "hashing test backend" in capsys.readouterr().err


def test_an_unavailable_model_raises_and_never_returns_vectors(monkeypatch):
    import sys
    import types

    e.use_backend("real")
    monkeypatch.setattr(e, "_session", None)

    def broken(*args, **kwargs):
        raise OSError("no network")

    # Stand-ins for the three libraries, so this test gives the same answer on a machine that has not installed them yet.
    monkeypatch.setitem(sys.modules, "huggingface_hub", types.SimpleNamespace(hf_hub_download=broken))
    monkeypatch.setitem(sys.modules, "onnxruntime", types.SimpleNamespace(SessionOptions=object, InferenceSession=object))
    monkeypatch.setitem(sys.modules, "tokenizers", types.SimpleNamespace(Tokenizer=object))
    with pytest.raises(e.EmbeddingUnavailable, match="no network"):
        e.embed(TEXTS)


@pytest.mark.model
@pytest.mark.skipif(__import__("os").environ.get("RUN_MODEL_TESTS") != "1", reason="set RUN_MODEL_TESTS=1 to run the real model")
def test_the_real_model_gives_sensible_vectors():
    e.use_backend("real")
    v = e.embed(["Kaeser launched a new oil-free compressor.", "Sullair introduced a new rotary screw compressor.", "Hotel prices rose sharply."])
    assert v.shape == (3, 384) and np.allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-4)
    assert float(v[0] @ v[1]) > float(v[0] @ v[2])
