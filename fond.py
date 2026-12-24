import base64, pathlib
import streamlit as st

def appliquer_fond():
    ici = pathlib.Path(__file__).parent
    # photos du dossier du projet, sinon celles de l'ancienne version
    fichiers = sorted((ici / "photos").glob("*.jp*g")) or sorted((ici.parent / "photos").glob("*.jp*g"))
    if not fichiers:
        return
    images = ["url(data:image/jpeg;base64,%s)" % base64.b64encode(f.read_bytes()).decode() for f in fichiers[:6]]
    n = len(images)
    etapes = "".join(f"{i*100/n:.1f}%,{(i+.8)*100/n:.1f}%{{background-image:{img}}}" for i, img in enumerate(images))
    st.markdown(f"""<style>
@keyframes diapo{{{etapes}100%{{background-image:{images[0]}}}}}
.stApp{{background:transparent}}
.stApp::before{{content:"";position:fixed;inset:0;z-index:-1;background:{images[0]} center/cover;animation:diapo {n*8}s infinite}}
header[data-testid="stHeader"]{{background:transparent}}
.block-container{{background:rgba(14,32,56,.78);border-radius:16px;margin-top:3rem;padding:2rem}}
@media (prefers-reduced-motion:reduce){{.stApp::before{{animation:none}}}}
</style>""", unsafe_allow_html=True)
