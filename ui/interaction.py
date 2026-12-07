import streamlit as st
from services.remote import catalog, sources, URL

# Session-local cache: no cross-user sharing; equipment is explicit.
def cached_catalog(source):
    import time
    key = ('catalog', URL, source)
    cache = st.session_state.setdefault('_ui_catalog_cache', {})
    now = time.monotonic()
    if key not in cache or now - cache[key][0] >= 60:
        cache[key] = (now, catalog(source))
    return cache[key][1]
