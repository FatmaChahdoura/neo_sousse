"""Choix d'un emplacement : clic sur la carte ou position actuelle de l'appareil."""
import json, urllib.parse, urllib.request
import folium, streamlit as st
from streamlit_folium import st_folium
from streamlit_js_eval import get_geolocation

def dans_sousse(lat, lon):
    return 35.7 <= lat <= 35.95 and 10.5 <= lon <= 10.75

@st.cache_data(ttl=86400, show_spinner=False)
def _geocoder(lat, lon):
    url = "https://nominatim.openstreetmap.org/reverse?" + urllib.parse.urlencode(
        {"format": "jsonv2", "lat": lat, "lon": lon, "accept-language": "fr"})
    req = urllib.request.Request(url, headers={"User-Agent": "NeoSousse-projet-etudiant/1.0"})
    with urllib.request.urlopen(req, timeout=6) as r:
        return json.load(r).get("address", {})

def formater(a, lat, lon):
    """Adresse courte ; les coordonnées remplacent la rue quand OpenStreetMap n'en donne pas."""
    rue = " ".join(x for x in (a.get("house_number"), a.get("road") or a.get("pedestrian")) if x)
    quartier = a.get("neighbourhood") or a.get("quarter") or a.get("suburb") or ""
    ville = " ".join(x for x in (a.get("postcode"), a.get("city") or a.get("town") or "Sousse") if x)
    morceaux = [rue or f"Point {lat}, {lon}", quartier, ville]
    return ", ".join(dict.fromkeys(m for m in morceaux if m))

def adresse_de(lat, lon):
    try:
        return formater(_geocoder(lat, lon), lat, lon)  # un échec n'est pas mis en cache
    except Exception:
        return formater({}, lat, lon)

def choisir_position(cle):
    """Affiche la carte et renvoie (lat, lon), ou None tant que rien n'est choisi."""
    etat = st.session_state
    if st.toggle("Utiliser ma position actuelle", key=f"{cle}_gps"):
        geo = get_geolocation(component_key=f"{cle}_geo")
        if geo is None:
            st.info("Autorisez la localisation dans le navigateur.")
        elif "coords" not in geo:
            st.warning("Position indisponible. Cliquez sur la carte.")
        elif not etat.get(f"{cle}_gps_lu"):
            c = geo["coords"]
            etat[f"{cle}_gps_lu"] = True
            etat[cle] = (round(c["latitude"], 5), round(c["longitude"], 5))
            st.caption(f"Précision annoncée : environ {c.get('accuracy', 0):.0f} m. Corrigez par un clic si besoin.")
    else:
        etat.pop(f"{cle}_gps_lu", None)

    point = etat.get(cle)
    carte = folium.Map(location=[35.815, 10.625], zoom_start=13)
    repere = folium.FeatureGroup()
    if point:
        folium.Marker(point, tooltip="Emplacement choisi").add_to(repere)
    retour = st_folium(carte, key=f"{cle}_carte", height=380, use_container_width=True,
                       center=point, feature_group_to_add=repere, returned_objects=["last_clicked"])
    clic = (retour or {}).get("last_clicked")
    if clic:
        nouveau = (round(clic["lat"], 5), round(clic["lng"], 5))
        if nouveau != etat.get(f"{cle}_clic"):
            etat[f"{cle}_clic"] = etat[cle] = nouveau
            st.rerun()
    if point and not dans_sousse(*point):
        st.error("Ce point est hors de Sousse. Choisissez un emplacement dans la ville.")
        return None
    return point
