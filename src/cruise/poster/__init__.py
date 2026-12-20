"""A0 French poster built from the experiment outputs (`python -m cruise.poster`)."""

from cruise.poster.build import build_poster
from cruise.poster.numbers import PosterInputError, fr_num, poster_numbers

__all__ = ["PosterInputError", "build_poster", "fr_num", "poster_numbers"]
