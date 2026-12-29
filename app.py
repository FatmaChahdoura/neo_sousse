from datetime import date
import pathlib
import time
import datetime as dt
import pandas as pd, pydeck as pdk, streamlit as st
import plotly.express as px
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from commun import moteur
from auth import hacher, verifier
from position import choisir_position, adresse_de
from fond import appliquer_fond

st.set_page_config(page_title="Sousse en direct", page_icon="🌊", layout="wide")
appliquer_fond()
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@400;800&display=swap');
h1,h2,h3,.hero,.big{font-family:'Bricolage Grotesque',sans-serif}
.hero{font-size:clamp(2rem,4vw,3.4rem);font-weight:800;line-height:1.1;margin:0 0 1.2rem}
.tile{border-top:4px solid var(--c);background:#17304F;padding:14px 18px;margin-bottom:12px;min-height:122px}
.big{font-size:2.6rem;font-weight:800;color:var(--c)}
</style>""", unsafe_allow_html=True)
engine = moteur()

@st.cache_resource
def mettre_a_jour_base():
    sql = (pathlib.Path(__file__).parent / "sql" / "04_inscription.sql").read_text(encoding="utf-8")
    with engine.begin() as cx:
        cx.exec_driver_sql(sql.replace("%", "%%"))
        demo = hacher("demo1234")  # mot de passe des comptes de démonstration
        cx.execute(text("UPDATE citoyen SET mot_de_passe=:h WHERE mot_de_passe IS NULL"), {"h": demo})
        cx.execute(text("UPDATE technicien SET mot_de_passe=:h WHERE mot_de_passe IS NULL"), {"h": demo})
        cx.execute(text("UPDATE administrateur SET mot_de_passe=:h WHERE mot_de_passe IS NULL"), {"h": demo})

mettre_a_jour_base()

def enregistrer(message):
    st.session_state["info"] = message
    st.cache_data.clear()
    st.rerun()

def connexion(table, cle, exemple):
    """Formulaire de connexion ; table vaut 'citoyen', 'technicien' ou 'administrateur'."""
    colonne = {"citoyen": "id_cit", "technicien": "id_tech", "administrateur": "id_admin"}[table]
    with st.form(f"connexion_{table}"):
        email = st.text_input("Email", key=f"email_{table}", placeholder=exemple)
        mdp = st.text_input("Mot de passe", type="password", key=f"mdp_{table}")
        if st.form_submit_button("Se connecter"):
            with engine.connect() as cx:
                r = cx.execute(text(f"SELECT {colonne}, mot_de_passe FROM {table} WHERE email=:e"),
                               {"e": email.strip().lower()}).first()
            if r and verifier(mdp, r[1]):
                st.session_state[cle] = int(r[0])
                st.rerun()
            st.error("Email ou mot de passe incorrect.")

@st.cache_data(ttl=30)
def q(sql):
    return pd.read_sql(sql, engine)

sites = q("""SELECT s.nom site, a.nom arrondissement, s.latitude::float lat, s.longitude::float lon, s.source_coord source
             FROM site s JOIN arrondissement a USING(id_arr) ORDER BY s.id_site""")
zones = list(sites.arrondissement.unique())
ESPACES = {"citoyen": ("👤", "citoyen", "citoyen_id"), "technicien": ("🔧", "technicien", "tech_id"),
           "admin": ("⚙️", "administrateur", "admin_id")}

def ouvrir(nom):
    st.session_state["espace"] = nom

espace = st.session_state.get("espace")
st.sidebar.button("📊 Tableau de bord", on_click=ouvrir, args=(None,), width="stretch",
                  type="secondary" if espace else "primary")
st.sidebar.markdown("**Mes espaces**")
for nom, (icone, libelle, cle) in ESPACES.items():
    prefixe = "Espace" if cle in st.session_state else "Connexion"
    st.sidebar.button(f"{icone} {prefixe} {libelle}", key=f"menu_{nom}", on_click=ouvrir, args=(nom,), width="stretch",
                      type="primary" if espace == nom else "secondary")

choix = zones
if not espace:
    st.sidebar.divider()
    choix = st.sidebar.multiselect("Arrondissements", zones, default=zones) or zones
    if st.sidebar.button("Actualiser les données"):
        st.cache_data.clear(); st.rerun()
st.sidebar.caption("Lieux réels. Capteurs, mesures, citoyens et trajets simulés.")

def filtrer(df):
    return df[df.arrondissement.isin(choix)]
sites = filtrer(sites)

def style(fig, h=360):
    fig.update_layout(height=h, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(l=10, r=10, t=30, b=10))
    return fig

COUL = {"actif": "#2BB3C0", "maintenance": "#F2C879", "hors_service": "#FF6B5E"}

# Fonds de carte sans étiquettes : le moteur de la carte écrit mal l'arabe (lettres séparées, à l'envers).
# Les noms des lieux sont ajoutés par l'application, en français.
CLAIR = "https://basemaps.cartocdn.com/gl/voyager-nolabels-gl-style/style.json"
SOMBRE = "https://basemaps.cartocdn.com/gl/dark-matter-nolabels-gl-style/style.json"

def carte(couches, texte, fond=CLAIR, pitch=0, bearing=0, centre=(35.810, 10.636), zoom=12):
    noms = pdk.Layer("TextLayer", data=sites[["site", "lat", "lon"]], get_position="[lon, lat]", get_text="site",
                     get_size=14, get_color=[255, 255, 255] if fond == SOMBRE else [14, 32, 56],
                     get_pixel_offset=[0, 18], character_set=pdk.types.String("auto"),
                     background=True, get_background_color=[14, 32, 56, 220] if fond == SOMBRE else [255, 255, 255, 220])
    st.pydeck_chart(pdk.Deck(map_style=fond, layers=[*couches, noms], tooltip={"text": texte},
        initial_view_state=pdk.ViewState(latitude=centre[0], longitude=centre[1], zoom=zoom, pitch=pitch, bearing=bearing)), height=540)

if espace == "citoyen":
    st.markdown('<div class="hero">Espace citoyen</div>', unsafe_allow_html=True)
    if "info" in st.session_state:
        st.success(st.session_state.pop("info"))
    moi = st.session_state.get("citoyen_id")

    if moi is None:
        g, dr = st.columns(2)
        with g:
            st.subheader("Se connecter")
            connexion("citoyen", "citoyen_id", "citoyen1@mail.example")
        with dr:
            st.subheader("S’inscrire")
            with st.form("inscription"):
                st.caption("Les champs marqués * sont obligatoires.")
                nom = st.text_input("Nom et prénom *")
                adresse = st.text_input("Adresse *")
                telephone = st.text_input("Téléphone *")
                email = st.text_input("Email *")
                mdp = st.text_input("Mot de passe (6 caractères au moins) *", type="password")
                modes = st.multiselect("Mobilité préférée (facultatif)", list(q("SELECT mode FROM mode_mobilite ORDER BY mode")["mode"]))
                if st.form_submit_button("S’inscrire"):
                    champs = {"nom et prénom": nom.strip(), "adresse": adresse.strip(), "téléphone": telephone.strip(),
                              "email": email.strip(), "mot de passe": mdp}
                    vides = [libelle for libelle, valeur in champs.items() if not valeur]
                    if vides:
                        st.error("Champs obligatoires à remplir : " + ", ".join(vides) + ".")
                    elif "@" not in email or len(mdp) < 6:
                        st.error("Indiquez un email valide et un mot de passe d’au moins 6 caractères.")
                    else:
                        try:
                            with engine.begin() as cx:
                                nouveau = cx.execute(text("""INSERT INTO citoyen(nom,adresse,telephone,email,score,mot_de_passe)
                                    VALUES(:n,:a,:t,:e,0,:m) RETURNING id_cit"""),
                                    {"n": nom.strip(), "a": adresse.strip(), "t": telephone.strip(),
                                     "e": email.strip().lower(), "m": hacher(mdp)}).scalar_one()
                                for m in modes:
                                    cx.execute(text("INSERT INTO preference VALUES(:c,:m)"), {"c": nouveau, "m": m})
                        except IntegrityError:
                            st.error("Cet email est déjà inscrit.")
                        else:
                            st.session_state["citoyen_id"] = int(nouveau)
                            enregistrer(f"Inscription enregistrée. Bienvenue {nom.strip()} !")
    else:
        x = q(f"""SELECT c.nom, c.adresse, c.telephone, c.email, c.score, string_agg(p.mode, ', ') AS preferences
            FROM citoyen c LEFT JOIN preference p USING(id_cit) WHERE c.id_cit={int(moi)} GROUP BY c.id_cit""").iloc[0]
        g, dr = st.columns([4, 1])
        g.subheader(f"Bonjour {x.nom}")
        if dr.button("Se déconnecter", key="sortir_citoyen"):
            del st.session_state["citoyen_id"]
            st.rerun()
        st.markdown(f"""- Adresse : {x.adresse}
- Téléphone : {x.telephone}
- Email : {x.email}
- Score d’engagement : {x.score}/100
- Mobilité préférée : {x.preferences or "non renseignée"}""")

        consultations = q("""SELECT k.id_consult, k.titre, k.date_consult, coalesce(c.nom,'Municipalité') AS propose_par,
            k.adresse, k.latitude::float AS lat, k.longitude::float AS lon,
            count(p.id_cit) AS participants FROM consultation k LEFT JOIN citoyen c ON c.id_cit=k.id_auteur
            LEFT JOIN participation p USING(id_consult) GROUP BY k.id_consult, c.nom ORDER BY k.date_consult DESC, k.id_consult DESC""")
        st.markdown("**Ajouter une consultation**")
        if st.session_state.pop("vider_consultation", False):
            for k in ("lieu_consult", "lieu_consult_gps", "titre_consult"):
                st.session_state.pop(k, None)
        titre = st.text_input("Titre de la consultation", key="titre_consult")
        date_c = st.date_input("Date", format="DD/MM/YYYY")
        point = None
        if st.toggle("Indiquer l’emplacement sur la carte", key="ouvrir_consult"):
            point = choisir_position("lieu_consult")
        adresse = ""
        if point:
            adresse = st.text_input("Adresse (modifiable)", value=adresse_de(*point),
                                    key=f"adresse_{point[0]}_{point[1]}")
            repere = st.text_input("Précision (rue, numéro, bâtiment ou repère proche)", key=f"repere_{point[0]}_{point[1]}")
            st.caption(f"Position exacte enregistrée : {point[0]}, {point[1]}")
            if repere.strip():
                adresse = f"{repere.strip()}, {adresse}"
        if st.button("Ajouter la consultation"):
            if not titre.strip():
                st.error("Indiquez un titre.")
            elif not point:
                st.error("Choisissez l’emplacement sur la carte.")
            else:
                with engine.begin() as cx:
                    cx.execute(text("""INSERT INTO consultation(titre,date_consult,id_auteur,latitude,longitude,adresse)
                        VALUES(:t,:d,:a,:la,:lo,:ad)"""),
                        {"t": titre.strip(), "d": date_c, "a": moi, "la": point[0], "lo": point[1], "ad": adresse.strip()})
                st.session_state["vider_consultation"] = True
                enregistrer("Consultation ajoutée : +10 points d’engagement.")
        st.subheader("Mon historique de participation")
        st.dataframe(q(f"""SELECT k.titre AS consultation, k.date_consult, p.date_participation FROM participation p
            JOIN consultation k USING(id_consult) WHERE p.id_cit={int(moi)} ORDER BY p.date_participation DESC"""),
            hide_index=True, width="stretch")
        st.subheader("Toutes les consultations")
        st.caption("Cliquez sur une consultation pour y participer.")
        selection = st.dataframe(consultations.drop(columns=["id_consult", "lat", "lon"]), hide_index=True, width="stretch",
                             on_select="rerun", selection_mode=["single-row", "single-cell"],
                             key=f"tab_consult_{len(consultations)}").selection
        lignes = list(selection.rows) or [c[0] for c in selection.cells]
        if lignes:
            k = consultations.iloc[lignes[0]]
            deja = not q(f"SELECT 1 FROM participation WHERE id_cit={int(moi)} AND id_consult={int(k.id_consult)}").empty
            if deja:
                st.info(f"Vous participez déjà à « {k.titre} ».")
            elif st.button(f"Participer à « {k.titre} »", type="primary"):
                with engine.begin() as cx:
                    cx.execute(text("INSERT INTO participation VALUES(:c,:k,current_date) ON CONFLICT DO NOTHING"),
                               {"c": moi, "k": int(k.id_consult)})
                enregistrer("Participation enregistrée : +5 points d’engagement.")
        situees = consultations.dropna(subset=["lat", "lon"])[["titre", "adresse", "lat", "lon"]]
        if not situees.empty:
            carte([pdk.Layer("ScatterplotLayer", data=situees, get_position="[lon, lat]", get_radius=60, radius_min_pixels=7,
                             get_fill_color=[124, 58, 237], pickable=True)], "{titre}\n{adresse}")
elif espace == "technicien":
    st.markdown('<div class="hero">Espace technicien</div>', unsafe_allow_html=True)
    if "info_tech" in st.session_state:
        st.success(st.session_state.pop("info_tech"))
    tech = st.session_state.get("tech_id")
    if tech is None:
        st.subheader("Connexion technicien")
        connexion("technicien", "tech_id", "tech1@neosousse.example")
    else:
        techs = q("SELECT id_tech, nom, certification FROM technicien ORDER BY id_tech")
        noms = {int(r.id_tech): f"{r.nom} ({r.certification})" for r in techs.itertuples()}
        g, dr = st.columns([4, 1])
        g.subheader(f"Connecté : {noms[tech]}")
        if dr.button("Se déconnecter", key="sortir_tech"):
            del st.session_state["tech_id"]
            st.rerun()

        ROLES = {"intervenant": "réparateur", "validateur": "vérificateur"}

        def lire(sql, **p):  # sans cache : les rôles changent pendant que d'autres techniciens travaillent
            with engine.connect() as cx:
                return pd.read_sql(text(sql), cx, params=p)

        def terminer(message):
            st.session_state["info_tech"] = message
            st.cache_data.clear()
            st.rerun()

        miens = lire("""SELECT a.uuid::text AS uuid, c.code, a.role, v.id_tech AS verificateur,
            EXISTS(SELECT 1 FROM intervention i WHERE i.uuid=a.uuid AND NOT i.validee) AS en_attente
            FROM affectation a JOIN capteur c USING(uuid)
            LEFT JOIN affectation v ON v.uuid=a.uuid AND v.role='validateur'
            WHERE a.id_tech=:t AND (c.statut<>'actif'
                OR EXISTS(SELECT 1 FROM intervention i WHERE i.uuid=a.uuid AND NOT i.validee))
            ORDER BY c.code""", t=tech)
        st.markdown("**Mes capteurs**")
        if miens.empty:
            st.info("L’administrateur ne vous a encore attribué aucun capteur.")
        for m in miens.itertuples():
            etat = "rapport en attente de vérification" if m.en_attente else "en cours"
            st.write(f"{m.code} : {ROLES[m.role]} ({etat})")

        for m in miens[(miens.role == "intervenant") & ~miens.en_attente.astype(bool)].itertuples():
            with st.expander(f"Saisir le rapport de réparation : {m.code}"):
                if pd.isna(m.verificateur):
                    st.info("L’administrateur doit d’abord attribuer un vérificateur à ce capteur.")
                    continue
                valideur = int(m.verificateur)
                st.caption(f"Vérificateur : {noms[valideur]}")
                with st.form(f"rapport_{m.uuid}"):
                    g, dr = st.columns(2)
                    nature = g.selectbox("Nature", ["predictive", "corrective", "curative"])
                    jour = dr.date_input("Date", format="DD/MM/YYYY", max_value=dt.date.today())
                    heure = g.time_input("Heure")
                    duree = dr.number_input("Durée (minutes)", min_value=1, value=45)
                    cout = g.number_input("Coût (DT)", min_value=0.0, value=100.0)
                    co2 = dr.number_input("Réduction de CO₂", min_value=0.0, value=0.0)
                    eco = st.number_input("Économie générée (DT, interventions prédictives)", min_value=0.0, value=0.0)
                    if st.form_submit_button("Envoyer au vérificateur"):
                        with engine.begin() as cx:
                            moy = cx.execute(text("SELECT avg(duree_min)::float, avg(cout)::float FROM intervention WHERE nature=:n"),
                                             {"n": nature}).first()
                            conforme = not (moy[0] and (duree > 1.5 * moy[0] or cout > 1.5 * moy[1]))
                            num = cx.execute(text("""INSERT INTO intervention(date_heure,nature,duree_min,cout,reduction_co2,economie,validation_ia,validee,uuid)
                                VALUES(:d,:n,:du,:c,:r,:e,:ia,false,:u) RETURNING id_interv"""),
                                {"d": dt.datetime.combine(jour, heure).astimezone(), "n": nature, "du": duree, "c": cout, "r": co2,
                                 "e": eco if nature == "predictive" else 0, "ia": conforme, "u": m.uuid}).scalar_one()
                            for t, r in ((tech, "intervenant"), (valideur, "validateur")):
                                cx.execute(text("INSERT INTO participe VALUES(:i,:t,:r)"), {"i": num, "t": t, "r": r})
                        terminer(f"Rapport n° {num} envoyé à {noms[valideur]}.")

        attente = lire("""SELECT i.id_interv AS numero, c.code AS capteur, i.nature, i.date_heure, i.duree_min, i.cout, i.validation_ia
            FROM intervention i JOIN capteur c USING(uuid) JOIN participe p USING(id_interv)
            WHERE NOT i.validee AND p.role='validateur' AND p.id_tech=:t ORDER BY 1""", t=tech)
        st.markdown("**Rapports à vérifier**")
        if attente.empty:
            st.info("Aucun rapport en attente de votre vérification.")
        else:
            st.dataframe(attente, hide_index=True, width="stretch")
            num = st.selectbox("Numéro à valider", [int(n) for n in attente.numero])
            if st.button("Valider l’intervention"):
                with engine.begin() as cx:
                    cx.execute(text("""UPDATE intervention SET validee=true WHERE id_interv=:i AND EXISTS(
                        SELECT 1 FROM participe WHERE id_interv=:i AND id_tech=:t AND role='validateur')"""),
                        {"i": num, "t": tech})
                    # le capteur réparé, puis vérifié, redevient actif (même transaction)
                    cx.execute(text("""UPDATE capteur SET statut='actif'
                        WHERE uuid=(SELECT uuid FROM intervention WHERE id_interv=:i AND validee)"""), {"i": num})
                    # réparation terminée : les deux rôles sont libérés
                    cx.execute(text("""DELETE FROM affectation
                        WHERE uuid=(SELECT uuid FROM intervention WHERE id_interv=:i AND validee)"""), {"i": num})
                terminer(f"Intervention n° {num} validée : le capteur est de nouveau actif.")
elif espace == "admin":
    st.markdown('<div class="hero">Administration</div>', unsafe_allow_html=True)
    if "info_admin" in st.session_state:
        st.success(st.session_state.pop("info_admin"))

    def termine(message):
        st.session_state["info_admin"] = message
        st.cache_data.clear()
        st.rerun()

    if st.session_state.get("admin_id") is None:
        st.subheader("Connexion administrateur")
        connexion("administrateur", "admin_id", "admin@neosousse.example")
    else:
        if st.button("Se déconnecter", key="sortir_admin"):
            del st.session_state["admin_id"]
            st.rerun()
        st.markdown("**Attribuer les rôles des techniciens**")
        techs = q("SELECT id_tech, nom, certification FROM technicien ORDER BY id_tech")
        noms_t = {0: "Aucun", **{int(r.id_tech): f"{r.nom} ({r.certification})" for r in techs.itertuples()}}
        liste = q("SELECT uuid::text AS uuid, code, type, statut FROM capteur WHERE statut IN ('maintenance','hors_service') ORDER BY code")
        capt = {r.uuid: f"{r.code} ({r.type}, {r.statut})" for r in liste.itertuples()}
        if not capt:
            st.info("Aucun capteur en maintenance ou hors service.")
        else:
            uuid = st.selectbox("Capteur à affecter", list(capt), format_func=capt.get)
            with engine.connect() as cx:
                pris = dict(cx.execute(text("SELECT role, id_tech FROM affectation WHERE uuid=:u"), {"u": uuid}).fetchall())
                en_attente = cx.execute(text("SELECT count(*) FROM intervention WHERE uuid=:u AND NOT validee"), {"u": uuid}).scalar()
            g, dr = st.columns(2)
            nouveaux = {}
            for col, role, libelle in ((g, "intervenant", "Réparateur"), (dr, "validateur", "Vérificateur")):
                actuel_t = int(pris.get(role, 0))
                nouveaux[role] = col.selectbox(libelle, list(noms_t), format_func=noms_t.get,
                                               index=list(noms_t).index(actuel_t), key=f"{role}_{uuid}")
                if actuel_t and nouveaux[role] != actuel_t:
                    col.warning(f"Ce capteur a déjà un {libelle.lower()} : {noms_t[actuel_t]}. Il sera remplacé.", icon="⚠️")
            meme = nouveaux["intervenant"] and nouveaux["intervenant"] == nouveaux["validateur"]
            if meme:
                st.error("Un technicien ne peut pas être à la fois réparateur et vérificateur du même capteur.", icon="⚠️")
            if en_attente:
                st.info("Un rapport de ce capteur attend sa vérification : les rôles sont modifiables après la validation.")
            if st.button("Enregistrer les rôles", disabled=bool(meme or en_attente)):
                try:
                    with engine.begin() as cx:
                        cx.execute(text("DELETE FROM affectation WHERE uuid=:u"), {"u": uuid})
                        for role, t in nouveaux.items():
                            if t:
                                cx.execute(text("INSERT INTO affectation(uuid,role,id_tech) VALUES(:u,:r,:t)"), {"u": uuid, "r": role, "t": t})
                except IntegrityError:
                    st.error("Enregistrement refusé par la base. Actualisez puis réessayez.")
                else:
                    termine(f"Rôles enregistrés pour le capteur {capt[uuid]}.")
            affectes = q("""SELECT c.code AS capteur,
                max(t.nom) FILTER (WHERE a.role='intervenant') AS reparateur,
                max(t.nom) FILTER (WHERE a.role='validateur') AS verificateur
                FROM affectation a JOIN capteur c USING(uuid) JOIN technicien t USING(id_tech)
            WHERE c.statut IN ('maintenance','hors_service') GROUP BY c.code ORDER BY c.code""")
            st.dataframe(affectes, hide_index=True, width="stretch")
        st.divider()
        props = q("SELECT id_prop, nom FROM proprietaire ORDER BY id_prop")
        noms_p = dict(zip(props.id_prop.astype(int), props.nom))
        lieux = q("SELECT id_site, nom FROM site ORDER BY id_site")
        noms_s = dict(zip(lieux.id_site.astype(int), lieux.nom))
        st.markdown("**Ajouter un capteur**")
        if st.session_state.pop("vider_capteur", False):
            for k in ("lieu_capteur", "lieu_capteur_gps"):
                st.session_state.pop(k, None)
        type_c = st.selectbox("Type", ["air", "trafic", "energie", "dechets", "eclairage"])
        prop_c = st.selectbox("Propriétaire", list(noms_p), format_func=noms_p.get)
        pose = st.date_input("Date d’installation", format="DD/MM/YYYY", max_value=dt.date.today())
        point = None
        if st.toggle("Placer le capteur sur la carte", key="ouvrir_capteur"):
            point = choisir_position("lieu_capteur")
        if point:
            with st.expander("Ajouter une nouvelle zone à cet endroit"):
                nom_z = st.text_input("Nom de la zone", key="nom_zone")
                arrs = q("SELECT id_arr, nom FROM arrondissement ORDER BY id_arr")
                noms_a = dict(zip(arrs.id_arr.astype(int), arrs.nom))
                arr_z = st.selectbox("Arrondissement", [*noms_a, 0], format_func=lambda i: noms_a.get(i, "Nouvel arrondissement"))
                nom_a = st.text_input("Nom du nouvel arrondissement", key="nom_arr") if arr_z == 0 else ""
                if st.button("Créer la zone"):
                    if not nom_z.strip() or (arr_z == 0 and not nom_a.strip()):
                        st.error("Indiquez le nom de la zone et, s’il est nouveau, celui de l’arrondissement.")
                    else:
                        try:
                            with engine.begin() as cx:
                                if arr_z == 0:
                                    arr_z = cx.execute(text("INSERT INTO arrondissement(nom) VALUES(:n) RETURNING id_arr"),
                                                       {"n": nom_a.strip()}).scalar_one()
                                cx.execute(text("""INSERT INTO site(nom,latitude,longitude,source_coord,id_arr)
                                    VALUES(:n,:la,:lo,:src,:a)"""),
                                    {"n": nom_z.strip(), "la": point[0], "lo": point[1], "a": int(arr_z),
                                     "src": f"https://www.openstreetmap.org/?mlat={point[0]}&mlon={point[1]}#map=17/{point[0]}/{point[1]}"})
                        except IntegrityError:
                            st.error("Une zone ou un arrondissement porte déjà ce nom.")
                        else:
                            st.session_state.pop(f"site_{point[0]}_{point[1]}", None)
                            termine(f"Zone « {nom_z.strip()} » créée. Vous pouvez maintenant y ajouter le capteur.")
            proche = q("SELECT id_site, latitude::float lat, longitude::float lon FROM site")
            proche["d"] = (proche.lat - point[0]) ** 2 + ((proche.lon - point[1]) * 0.81) ** 2
            defaut = int(proche.sort_values("d").id_site.iloc[0])
            site_c = st.selectbox("Lieu de rattachement (le plus proche est proposé)", list(noms_s), format_func=noms_s.get,
                                  index=list(noms_s).index(defaut), key=f"site_{point[0]}_{point[1]}")
            st.caption(f"Position : {point[0]}, {point[1]}. {adresse_de(*point)}")
        if st.button("Ajouter le capteur"):
            if not point:
                st.error("Placez d’abord le capteur sur la carte.")
            else:
                with engine.begin() as cx:
                    cx.execute(text("LOCK TABLE capteur IN SHARE ROW EXCLUSIVE MODE"))
                    n = cx.execute(text("SELECT coalesce(max(split_part(code,'-',3)::int),-1)+1 FROM capteur WHERE id_site=:s"),
                                   {"s": site_c}).scalar_one()
                    code_c = f"CAP-{site_c}-{n:02d}"
                    cx.execute(text("""INSERT INTO capteur(code,type,statut,latitude,longitude,date_installation,id_site,id_prop)
                        VALUES(:c,:t,'actif',:la,:lo,:d,:s,:p)"""),
                        {"c": code_c, "t": type_c, "la": point[0], "lo": point[1], "d": pose, "s": site_c, "p": prop_c})
                st.session_state["vider_capteur"] = True
                termine(f"Capteur {code_c} ajouté.")

        # la clé change après un ajout réussi : le formulaire se vide, mais reste rempli en cas d'erreur
        n_prop = st.session_state.get("n_prop", 0)
        with st.form(f"nouveau_proprietaire_{n_prop}"):
            st.markdown("**Ajouter un propriétaire**")
            st.caption("Tous les champs sont obligatoires (*).")
            nom_p = st.text_input("Nom du propriétaire *", key=f"nom_p_{n_prop}").strip()
            nature_p = st.selectbox("Nature *", ["partenaire", "municipalite"], key=f"nature_p_{n_prop}")
            adr_p = st.text_input("Adresse du propriétaire *", key=f"adr_p_{n_prop}").strip()
            tel_p = st.text_input("Téléphone du propriétaire *", key=f"tel_p_{n_prop}").strip()
            mail_p = st.text_input("Email du propriétaire *", key=f"mail_p_{n_prop}").strip().lower()
            if st.form_submit_button("Ajouter le propriétaire"):
                champs = {"nom": nom_p, "adresse": adr_p, "téléphone": tel_p, "email": mail_p}
                vides = [libelle for libelle, valeur in champs.items() if not valeur]
                if vides:
                    st.error("Champs obligatoires à remplir : " + ", ".join(vides) + ".")
                elif "@" not in mail_p:
                    st.error("Indiquez un email valide.")
                else:
                    try:
                        with engine.begin() as cx:
                            cx.execute(text("INSERT INTO proprietaire(nom,type_prop,adresse,telephone,email) VALUES(:n,:t,:a,:te,:e)"),
                                       {"n": nom_p, "t": nature_p, "a": adr_p, "te": tel_p, "e": mail_p})
                    except IntegrityError:
                        st.error("Cet email est déjà utilisé.")
                    else:
                        st.session_state["n_prop"] = n_prop + 1
                        termine("Propriétaire ajouté.")

        parc_c = q("SELECT code, statut FROM capteur ORDER BY code")
        actuel = dict(zip(parc_c.code, parc_c.statut))
        with st.form("statut"):
            st.markdown("**Changer le statut d’un capteur**")
            cible = st.selectbox("Capteur", list(actuel), format_func=lambda c: f"{c} (actuellement {actuel[c]})")
            etat = st.selectbox("Nouveau statut", ["actif", "maintenance", "hors_service"])
            if st.form_submit_button("Changer le statut"):
                with engine.begin() as cx:
                    cx.execute(text("UPDATE capteur SET statut=:s WHERE code=:c"), {"s": etat, "c": cible})
                termine(f"Capteur {cible} : statut « {etat} ».")
if espace:
    st.stop()

pol = filtrer(q("SELECT * FROM v_pollution"))
if pol.empty:
    st.warning("Aucune mesure sur les dernières 24 h. Lancez : python etl.py"); st.stop()
pol = pol.astype({"pm25": float})
capteurs = filtrer(q("""SELECT c.code, c.type, c.statut, c.latitude::float lat, c.longitude::float lon,
    s.nom site, a.nom arrondissement FROM capteur c JOIN site s USING(id_site) JOIN arrondissement a USING(id_arr)"""))

pire = pol.groupby("arrondissement").pm25.mean().idxmax()
st.markdown(f'<div class="hero">{pire} respire le moins bien aujourd’hui</div>', unsafe_allow_html=True)

def tuile(col, texte, valeur, couleur):
    col.markdown(f'<div class="tile" style="--c:{couleur}"><div class="big">{valeur}</div>{texte}</div>', unsafe_allow_html=True)
pred = q("SELECT * FROM v_predictif")
a, b, c, d = st.columns(4)
tuile(a, "PM2.5 moyen sur 24 h (µg/m³)", f"{pol.pm25.mean():.1f}", "#FF6B5E")
tuile(b, "Capteurs actifs", f"{(capteurs.statut=='actif').mean():.0%}", "#2BB3C0")
tuile(c, "Interventions prédictives ce mois (toute la ville)", int(pred.nb[0]), "#A99BFF")
tuile(d, "DT économisés ce mois (toute la ville)", f"{float(pred.economie[0]):.0f}", "#F2C879")

alertes = pol[pol.pm25 > 15]
if not alertes.empty:
    liste = " ; ".join(f"{r.site} ({r.pm25} µg/m³)" for r in alertes.itertuples())
    signaler = st.error if alertes.pm25.max() > 25 else st.warning
    signaler(f"Alerte pollution : PM2.5 au-dessus du seuil OMS sur 24 h (15 µg/m³) à {liste}.", icon="⚠️")
    with st.expander("Conseils aux habitants"):
        st.markdown("""- Personnes sensibles (enfants, personnes âgées, malades respiratoires ou cardiaques) : limiter les efforts prolongés dehors.
- Faire du sport loin des zones signalées et des grands axes.
- Préférer le bus, le vélo sur les axes calmes ou le covoiturage.""")

t0, t1, t2, t5, t3, t4, t6 = st.tabs(["📰 Actualités", "🗺️ Pollution", "📡 Capteurs", "🔧 Interventions", "🌱 Citoyens", "🚐 Véhicules", "📈 Analyses"])
with t0:
    def actu(rubrique, titre, texte, donnees=None):
        with st.container(border=True):
            st.caption(f"{rubrique} · {date.today():%d/%m/%Y}")
            st.subheader(titre)
            st.write(texte)
            if donnees is not None:
                with st.expander("En savoir plus"):
                    st.dataframe(donnees, hide_index=True, width="stretch")
    tout_pol, dispo_v, cit_v, tr_v = q("SELECT * FROM v_pollution"), q("SELECT * FROM v_disponibilite"), q("SELECT * FROM v_citoyens"), q("SELECT * FROM v_trajets")
    p, t = tout_pol.iloc[0], tr_v.iloc[0]
    actu("🌫️ Qualité de l’air", f"{p.site}, zone la plus polluée des dernières 24 heures",
         f"Les capteurs de l’arrondissement {p.arrondissement} y ont relevé en moyenne {p.pm25} µg/m³ de PM2.5.", tout_pol)
    gauche, droite = st.columns(2)
    with gauche:
        d = dispo_v.sort_values("taux", ascending=False).iloc[0]
        actu("📡 Réseau de capteurs", f"{d.arrondissement} en tête pour la disponibilité des capteurs",
             " · ".join(f"{r.arrondissement} : {r.taux} %" for r in dispo_v.itertuples()), dispo_v)
        actu("🔧 Maintenance", f"{int(pred.nb[0])} interventions prédictives ce mois-ci",
             f"Elles ont permis d’économiser {float(pred.economie[0]):.2f} DT.")
    with droite:
        actu("🌱 Vie citoyenne", f"{cit_v.nom[0]}, à la tête de l’engagement citoyen",
             "Le podium : " + ", ".join(f"{r.nom} ({r.score}/100)" for r in cit_v.head(3).itertuples()) + ".", cit_v)
        actu("🚐 Mobilité", f"Record d’économie de CO₂ pour le véhicule {t.plaque}",
             f"Son trajet de {t.origine} à {t.destination} a permis d’économiser {t.eco_co2} de CO₂.",
             tr_v[["plaque", "origine", "destination", "duree_min", "eco_co2"]])

with t1:
    pts = sites.merge(pol[["site", "pm25"]], on="site")
    vue = st.radio("Vue", ["Ville en 3D", "Carte thermique"], horizontal=True, label_visibility="collapsed")
    if vue == "Ville en 3D":
        carte([pdk.Layer("ColumnLayer", data=pts, get_position="[lon, lat]", get_elevation="pm25", elevation_scale=28,
                         radius=160, pickable=True, get_fill_color="[255, 230 - pm25 * 6, 80, 230]")],
              "{site}\n{arrondissement}\nPM2.5 : {pm25}", fond=SOMBRE, pitch=50, bearing=-15)
        st.caption("Plus la colonne est haute, plus l’air est pollué.")
    else:
        carte([
            pdk.Layer("HeatmapLayer", data=pts, get_position="[lon, lat]", get_weight="pm25", aggregation="MEAN", radius_pixels=70, opacity=0.55),
            pdk.Layer("ScatterplotLayer", data=pts, get_position="[lon, lat]", get_radius=110, get_fill_color=[14, 32, 56, 230], pickable=True),
        ], "{site}\n{arrondissement}\nPM2.5 : {pm25}")
    fig = px.bar(pol, x="site", y="pm25", color="arrondissement", labels={"site": "", "pm25": "PM2.5 (µg/m³)", "arrondissement": ""})
    fig.add_hline(y=15, line_dash="dash", line_color="#FFFFFF", annotation_text="Seuil OMS sur 24 h")
    fig.update_xaxes(categoryorder="total descending")
    st.plotly_chart(style(fig), width="stretch")
    heures = filtrer(q("""SELECT m.horodatage AS heure, a.nom arrondissement, avg(m.valeur)::float pm25
        FROM mesure m JOIN capteur c USING(uuid) JOIN site s USING(id_site) JOIN arrondissement a USING(id_arr)
        WHERE m.grandeur='PM2.5' AND m.horodatage > now()-interval '24 hours' AND m.horodatage <= now()
        GROUP BY 1, 2 ORDER BY 1"""))
    fig = px.line(heures, x="heure", y="pm25", color="arrondissement", labels={"heure": "", "pm25": "PM2.5", "arrondissement": ""})
    fig.add_hline(y=15, line_dash="dash", line_color="#FFFFFF", annotation_text="Seuil OMS sur 24 h")
    st.plotly_chart(style(fig), width="stretch")
    with st.expander("Vérifier la position des lieux"):
        st.dataframe(sites, hide_index=True, column_config={"source": st.column_config.LinkColumn("source")})
with t2:
    fiches = filtrer(q("""SELECT c.uuid::text AS uuid, c.code, c.type, c.statut, c.latitude::float lat, c.longitude::float lon,
        s.nom site, a.nom arrondissement, c.date_installation, p.nom proprietaire, p.type_prop, p.adresse, p.telephone, p.email
        FROM capteur c JOIN site s USING(id_site) JOIN arrondissement a USING(id_arr) JOIN proprietaire p USING(id_prop) ORDER BY c.code"""))
    code = st.selectbox("Choisir un capteur", fiches.code)
    f = fiches[fiches.code == code].iloc[0]
    g, dr = st.columns(2)
    g.markdown(f"""**Capteur {f.code}**
- UUID : `{f.uuid}`
- Type : {f.type}
- Statut : {f.statut}
- Position : {f.lat:.5f}, {f.lon:.5f}
- Lieu : {f.site}, {f.arrondissement}
- Installé le : {f.date_installation:%d/%m/%Y}""")
    dr.markdown(f"""**Propriétaire**
- Nom : {f.proprietaire}
- Nature : {"municipalité" if f.type_prop == "municipalite" else "partenaire privé"}
- Adresse : {f.adresse}
- Téléphone : {f.telephone}
- Email : {f.email}""")
    capteurs = capteurs.assign(couleur=capteurs.statut.map({k: [int(v[i:i+2], 16) for i in (1, 3, 5)] for k, v in COUL.items()}))
    carte([pdk.Layer("ScatterplotLayer", data=capteurs, get_position="[lon, lat]", get_radius=12, radius_min_pixels=5,
                     get_fill_color="couleur", pickable=True),
           pdk.Layer("ScatterplotLayer", data=fiches[fiches.code == code][["code", "type", "statut", "site", "lat", "lon"]],
                     get_position="[lon, lat]", get_radius=30, radius_min_pixels=14, filled=False, stroked=True,
                     get_line_color=[124, 58, 237], line_width_min_pixels=4)],
          "{code} ({type})\n{statut}\n{site}", centre=(f.lat, f.lon), zoom=15)
    st.dataframe(fiches[["uuid", "code", "type", "statut", "lat", "lon", "site", "arrondissement", "proprietaire", "date_installation"]],
                 hide_index=True, width="stretch")
    g, dr = st.columns(2)
    g.plotly_chart(style(px.sunburst(capteurs, path=["arrondissement", "statut"], color="statut",
                                     color_discrete_map={**COUL, "(?)": "#3A5A80"})), width="stretch")
    dr.plotly_chart(style(px.histogram(capteurs, x="type", color="statut", color_discrete_map=COUL)), width="stretch")
    dispo = filtrer(q("SELECT * FROM v_disponibilite")).astype({"taux": float})
    st.plotly_chart(style(px.bar(dispo, x="taux", y="arrondissement", orientation="h",
                                 labels={"taux": "Disponibilité (%)", "arrondissement": ""}), 260), width="stretch")
    st.subheader("Capteurs à inspecter")
    st.dataframe(q("SELECT * FROM v_a_inspecter"), hide_index=True, width="stretch")
with t5:
    st.subheader("Historique des interventions")
    interv = q("""SELECT i.id_interv AS numero, i.date_heure, c.code AS capteur, i.nature, i.duree_min, i.cout::float cout,
        i.reduction_co2::float reduction_co2, i.economie::float economie,
        string_agg(t.nom || ' (' || t.certification || ')', ', ') FILTER (WHERE p.role='intervenant') AS intervenant,
        string_agg(t.nom || ' (' || t.certification || ')', ', ') FILTER (WHERE p.role='validateur') AS validateur,
        i.validation_ia, i.validee,
        CASE WHEN i.duree_min > 1.5 * avg(i.duree_min) OVER (PARTITION BY i.nature) THEN 'durée inhabituelle'
             WHEN i.cout > 1.5 * avg(i.cout) OVER (PARTITION BY i.nature) THEN 'coût inhabituel'
             ELSE 'conforme' END AS controle_auto
        FROM intervention i JOIN capteur c USING(uuid) JOIN participe p USING(id_interv) JOIN technicien t USING(id_tech)
        GROUP BY i.id_interv, c.code ORDER BY i.date_heure DESC""")
    natures = st.multiselect("Nature", ["predictive", "corrective", "curative"], default=["predictive", "corrective", "curative"])
    vu = interv[interv.nature.isin(natures)]
    a, b, c, d = st.columns(4)
    tuile(a, "Interventions", len(vu), "#2BB3C0")
    tuile(b, "Coût total (DT)", f"{vu.cout.sum():.0f}", "#FF6B5E")
    tuile(c, "Réduction CO₂ cumulée", f"{vu.reduction_co2.sum():.0f}", "#A99BFF")
    tuile(d, "Signalées par le contrôle", int((vu.controle_auto != "conforme").sum()), "#F2C879")
    st.dataframe(vu, hide_index=True, width="stretch",
                 column_config={"date_heure": st.column_config.DatetimeColumn("date et heure", format="DD/MM/YYYY HH:mm")})
    st.caption("Le contrôle automatique est une règle simulée : il signale une durée ou un coût supérieur à 1,5 fois la moyenne de la même nature.")

with t3:
    st.subheader("Les citoyens les plus engagés")
    cit = q("SELECT * FROM v_citoyens")
    for col, medaille, r in zip(st.columns(3), "🥇🥈🥉", cit.head(3).itertuples()):
        tuile(col, f"{medaille} {r.nom}", r.score, "#F2C879")
    st.dataframe(cit, hide_index=True, width="stretch",
                 column_config={"score": st.column_config.ProgressColumn("score", min_value=0, max_value=100, format="%d")})

with t4:
    etapes = q("""SELECT t.plaque, o.nom origine, d.nom destination, o.latitude::float lat_o, o.longitude::float lon_o,
        d.latitude::float lat_d, d.longitude::float lon_d FROM trajet t
        JOIN site o ON o.id_site=t.id_origine JOIN site d ON d.id_site=t.id_destination ORDER BY t.plaque, t.date_depart""")

    @st.fragment(run_every=3)
    def suivi():
        positions = []
        for i, (plaque, ts) in enumerate(etapes.groupby("plaque")):
            n, part = divmod(time.time() / 60 + i * 0.3, 1)  # un trajet simulé par minute
            e = ts.iloc[int(n) % len(ts)]
            positions.append({"plaque": plaque, "lat": e.lat_o + (e.lat_d - e.lat_o) * part,
                              "lon": e.lon_o + (e.lon_d - e.lon_o) * part,
                              "trajet": f"{e.origine} → {e.destination}", "avancement": f"{part:.0%}"})
        with engine.begin() as cx:
            cx.execute(text("INSERT INTO position_vehicule VALUES(:plaque, now(), :lat, :lon) ON CONFLICT DO NOTHING"), positions)
            cx.execute(text("DELETE FROM position_vehicule WHERE horodatage < now() - interval '1 day'"))
        pos = pd.DataFrame(positions)
        carte([pdk.Layer("ScatterplotLayer", data=pos, get_position="[lon, lat]", get_radius=90, radius_min_pixels=9,
                         get_fill_color=[124, 58, 237], pickable=True)], "{plaque}\n{trajet}\n{avancement}")
        st.dataframe(pos, hide_index=True, width="stretch")

    st.subheader("Suivi en temps réel")
    st.caption("Déplacements simulés en ligne droite, accélérés (un trajet par minute), enregistrés dans position_vehicule toutes les 3 secondes.")
    suivi()
    st.subheader("Véhicules")
    parc = q("""SELECT v.plaque, v.type, v.energie, count(t.id_trajet) trajets, sum(t.duree_min) minutes, sum(t.eco_co2)::float co2_economise
        FROM vehicule v LEFT JOIN trajet t USING(plaque) GROUP BY v.plaque ORDER BY v.plaque""")
    st.dataframe(parc, hide_index=True, width="stretch")
    lequel = st.selectbox("Trajets du véhicule", parc.plaque)
    histo = q("""SELECT t.plaque, t.date_depart, o.nom origine, d.nom destination, t.duree_min, t.eco_co2::float eco_co2
        FROM trajet t JOIN site o ON o.id_site=t.id_origine JOIN site d ON d.id_site=t.id_destination ORDER BY t.date_depart DESC""")
    st.dataframe(histo[histo.plaque == lequel], hide_index=True, width="stretch")
    st.subheader("Les 10 meilleurs trajets")
    tr = q("SELECT * FROM v_trajets").astype({k: float for k in ["eco_co2", "lat_o", "lon_o", "lat_d", "lon_d"]})
    carte([pdk.Layer("ArcLayer", data=tr, get_source_position="[lon_o, lat_o]", get_target_position="[lon_d, lat_d]",
                     get_source_color=[43, 179, 192], get_target_color=[255, 107, 94], get_width=4, pickable=True)],
          "{origine} → {destination}\n{plaque}\nCO₂ économisé : {eco_co2}")
    tr["trajet"] = tr.origine + " → " + tr.destination + " (" + tr.plaque + ")"
    tr["libelle"] = tr.trajet + " #" + (tr.index + 1).astype(str)
    fig = px.bar(tr, x="eco_co2", y="libelle", color="eco_co2", color_continuous_scale="Teal",
                 labels={"eco_co2": "CO₂ économisé", "libelle": ""})
    fig.update_yaxes(categoryorder="total ascending")
    st.plotly_chart(style(fig, 420), width="stretch")
    st.dataframe(tr[["plaque", "origine", "destination", "duree_min", "eco_co2"]], hide_index=True, width="stretch")

with t6:
    st.subheader("Capteurs à risque de panne")
    risque = q("SELECT * FROM v_risque_panne LIMIT 10")
    fig = px.bar(risque, x="risque", y="code", color="statut", color_discrete_map=COUL, hover_data=["site", "type", "pannes"],
                 labels={"risque": "Indice de risque sur 100", "code": ""})
    fig.update_yaxes(categoryorder="total ascending")
    st.plotly_chart(style(fig), width="stretch")
    st.caption("Indice calculé par une règle : statut, nombre de pannes et âge du capteur.")

    st.subheader("Évolution de la pollution par site")
    evo = q("SELECT * FROM v_evolution").astype({"veille": float, "dernieres_24h": float, "variation_pct": float})
    fig = px.bar(evo, x="site", y=["veille", "dernieres_24h"], barmode="group", labels={"site": "", "value": "PM2.5", "variable": ""})
    st.plotly_chart(style(fig), width="stretch")
    st.dataframe(evo, hide_index=True, width="stretch")

    st.subheader("Rentabilité de la maintenance prédictive")
    renta = q("SELECT * FROM v_rentabilite")
    st.dataframe(renta, hide_index=True, width="stretch")
    st.caption("DT économisés pour 1 DT dépensé, sur les interventions validées.")
