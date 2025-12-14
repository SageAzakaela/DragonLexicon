from pathlib import Path
from typing import Optional, Union

PathLike = Union[str, Path]
API_KEY_FILENAME = "APIKEY"


def load_api_key(file_path: Optional[PathLike] = None) -> Optional[str]:
    """
    Read the OpenAI API key from a text file named APIKEY (or a provided path).
    Returns the key string or None if the file is missing/invalid.
    """
    if file_path is None:
        file_path = Path(__file__).resolve().parent / API_KEY_FILENAME

    path = Path(file_path)
    try:
        api_key = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        print(f"OpenAI API key file '{path}' not found. Create an 'APIKEY' file with your key.")
        return None
    except OSError as exc:
        print(f"Could not read API key file '{path}': {exc}")
        return None

    if not api_key:
        print(f"OpenAI API key file '{path}' is empty.")
        return None

    return api_key
