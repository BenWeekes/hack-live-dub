"""Explicit provider selection with common 16-kHz input and 24-kHz output callbacks."""
from .live_translate import GeminiTranslation, load_key
from .palabra_translate import PalabraTranslation, credentials


def make_translation(provider, language, on_audio, on_caption, gemini_env=None, on_target=None, palabra_model="standard", palabra_input_chunk_ms=320):
    if provider=='gemini':
        key=load_key(gemini_env)
        if not key:raise ValueError('Gemini is not configured')
        return GeminiTranslation(key,language,on_audio,on_caption)
    if provider=='palabra':
        config=credentials()
        if not (config['PALABRA_API_KEY'] or (config['PALABRA_CLIENT_ID'] and config['PALABRA_CLIENT_SECRET'])):
            raise ValueError('Palabra is not configured')
        return PalabraTranslation(config,language,on_audio,on_caption,on_target,model=palabra_model,input_chunk_ms=palabra_input_chunk_ms)
    raise ValueError('Unknown translation provider')
