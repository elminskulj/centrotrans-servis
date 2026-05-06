import streamlit as st
import sqlite3
from datetime import datetime
import io
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4

# --- KONFIGURACIJA ---
st.set_page_config(page_title="Centrotrans - Održavanje", layout="wide")

# --- FUNKCIJA ZA BAZU ---
def get_db():
    conn = sqlite3.connect("centrotrans_final.db", check_same_thread=False)
    cursor = conn.cursor()
    # Kreiranje tablica
    cursor.execute("CREATE TABLE IF NOT EXISTS korisnici (username TEXT UNIQUE, password TEXT, uloga TEXT)")
    cursor.execute("CREATE TABLE IF NOT EXISTS nalozi (id INTEGER PRIMARY KEY AUTOINCREMENT, vozilo TEXT, mehanicar TEXT, status TEXT, prioritet TEXT, v_start TEXT, v_stop TEXT, prijavio TEXT)")
    cursor.execute("CREATE TABLE IF NOT EXISTS stavke (id INTEGER PRIMARY KEY AUTOINCREMENT, nalog_id INTEGER, opis TEXT, zavrseno INTEGER DEFAULT 0)")
    
    # Provjera i dodavanje početnih korisnika
    cursor.execute("SELECT COUNT(*) FROM korisnici")
    if cursor.fetchone()[0] == 0:
        korisnici = [
            ('sef', '123', 'poslovođa'),
            ('pero', '123', 'mehaničar'),
            ('vozac', '123', 'vozač')
        ]
        cursor.executemany("INSERT INTO korisnici (username, password, uloga) VALUES (?, ?, ?)", korisnici)
        conn.commit()
    return conn, cursor

conn, cursor = get_db()

# --- POMOĆNA FUNKCIJA ZA PDF ---
def generiraj_pdf(n_id, reg, meh, s, e, prij, prio):
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 800, f"CENTROTRANS - RADNI NALOG #{n_id}")
    c.setFont("Helvetica", 12)
    c.drawString(50, 770, f"Vozilo: {reg} | Prioritet: {prio}")
    c.drawString(50, 755, f"Prijavio: {prij} | Radnik: {meh}")
    c.drawString(50, 740, f"Vrijeme: {s} - {e}")
    c.line(50, 730, 550, 730)
    
    y = 710
    cursor.execute("SELECT opis, zavrseno FROM stavke WHERE nalog_id=?", (n_id,))
    for opis, zav in cursor.fetchall():
        status = "[ODRADJENO]" if zav else "[PRENESENO]"
        c.drawString(70, y, f"{status} {opis}")
        y -= 20
    c.save()
    return buffer.getvalue()

# --- LOGIN SUSTAV ---
if 'logged_in' not in st.session_state:
    st.session_state.logged_in = False

if not st.session_state.logged_in:
    st.title("🚌 Centrotrans - Održavanje")
    st.subheader("Prijava u sustav")
    
    u = st.text_input("Korisničko ime")
    p = st.text_input("Lozinka", type="password")
    
    if st.button("Prijavi se"):
        # HITNA POMOĆ: Uvijek dopusti admin/admin
        if u == "admin" and p == "admin":
            st.session_state.logged_in = True
            st.session_state.user = "admin"
            st.session_state.uloga = "poslovođa"
            st.rerun()
        
        # Standardna provjera baze
        cursor.execute("SELECT uloga FROM korisnici WHERE username=? AND password=?", (u, p))
        rez = cursor.fetchone()
        if rez:
            st.session_state.logged_in = True
            st.session_state.user = u
            st.session_state.uloga = rez[0]
            st.rerun()
        else:
            st.error("Pogrešni podaci. Pokušajte s admin / admin ako 'sef' ne radi.")
else:
    # --- NAVBAR ---
    st.sidebar.title("Centrotrans")
    st.sidebar.write(f"Korisnik: **{st.session_state.user}**")
    st.sidebar.write(f"Uloga: **{st.session_state.uloga}**")
    if st.sidebar.button("Odjavi se"):
        st.session_state.logged_in = False
        st.rerun()

    # --- SUČELJE: VOZAČ ---
    if st.session_state.uloga == "vozač":
        st.header("📋 Nova prijava kvara")
        reg = st.text_input("Registracija vozila (OBAVEZNO)").upper().strip()
        
        if reg:
            cursor.execute("SELECT s.opis FROM stavke s JOIN nalozi n ON s.nalog_id=n.id WHERE n.vozilo=? AND s.zavrseno=0", (reg,))
            dugovi = cursor.fetchall()
            if dugovi:
                st.warning(f"⚠️ PAŽNJA: Ovo vozilo ima neurađene stavke:")
                for d in dugovi: st.write(f"• {d[0]}")

        stavke_input = st.text_area("Popis kvarova (svaki kvar u novi red):", placeholder="Npr.\nLupa u trapu\nKlima ne hladi")
        prio = st.select_slider("Hitnost", options=["Nizak", "Srednji", "Visok"], value="Srednji")
        
        if st.button("POŠALJI POSLOVOĐI"):
            if not reg: st.error("Morate unijeti registraciju!")
            elif not stavke_input.strip(): st.error("Unesite barem jedan kvar!")
            else:
                cursor.execute("INSERT INTO nalozi (vozilo, status, prioritet, prijavio) VALUES (?, 'Novo', ?, ?)", (reg, prio, st.session_state.user))
                n_id = cursor.lastrowid
                for s in stavke_input.split('\n'):
                    if s.strip(): cursor.execute("INSERT INTO stavke (nalog_id, opis) VALUES (?, ?)", (n_id, s.strip()))
                conn.commit()
                st.success(f"Nalog za {reg} poslan!")

    # --- SUČELJE: POSLOVOĐA ---
    elif st.session_state.uloga == "poslovođa":
        t1, t2, t3 = st.tabs(["📌 Aktivni Nalozi", "📂 Arhiva Detaljno", "👥 Radnici"])
        
        with t1:
            st.subheader("Nalozi za dodjelu")
            cursor.execute("SELECT id, vozilo, prijavio, prioritet FROM nalozi WHERE mehanicar IS NULL OR mehanicar=''")
            nalozi = cursor.fetchall()
            if not nalozi: st.write("Nema novih prijava.")
            for nid, r, p_ime, p_rank in nalozi:
                with st.expander(f"RN#{nid} - {r} (Prioritet: {p_rank})"):
                    cursor.execute("SELECT opis FROM stavke WHERE nalog_id=?", (nid,))
                    for s in cursor.fetchall(): st.write(f"- {s[0]}")
                    
                    cursor.execute("SELECT username FROM korisnici WHERE uloga='mehaničar'")
                    meh_lista = [m[0] for m in cursor.fetchall()]
                    odabrani = st.selectbox("Dodijeli radniku:", ["-- Odaberi --"] + meh_lista, key=f"sel_{nid}")
                    if odabrani != "-- Odaberi --":
                        if st.button("DODIJELI", key=f"btn_{nid}"):
                            cursor.execute("UPDATE nalozi SET mehanicar=?, status='Dodijeljeno' WHERE id=?", (odabrani, nid))
                            conn.commit()
                            st.rerun()

        with t2:
            st.subheader("Povijest svih radova")
            cursor.execute("SELECT id, vozilo, mehanicar, v_start, v_stop, prijavio, prioritet FROM nalozi WHERE status='Zatvoreno' ORDER BY id DESC")
            for n in cursor.fetchall():
                with st.expander(f"ZAVRŠENO: #{n[0]} - {n[1]} (Radio: {n[2]})"):
                    col1, col2 = st.columns(2)
                    col1.write(f"**Prijavio:** {n[5]} | **Prioritet:** {n[6]}")
                    col1.write(f"**Vrijeme:** {n[3]} do {n[4]}")
                    cursor.execute("SELECT opis, zavrseno FROM stavke WHERE nalog_id=?", (n[0],))
                    for o, z in cursor.fetchall(): col2.write(f"{'✅' if z else '❌'} {o}")
                    pdf_data = generiraj_pdf(n[0], n[1], n[2], n[3], n[4], n[5], n[6])
                    st.download_button("🖨️ PDF", data=pdf_data, file_name=f"Nalog_{n[0]}.pdf", key=f"pdf_{n[0]}")

        with t3:
            st.subheader("Upravljanje timom")
            nu = st.text_input("Novo korisničko ime")
            np = st.text_input("Lozinka")
            nr = st.selectbox("Uloga", ["mehaničar", "vozač", "poslovođa"])
            if st.button("DODAJ"):
                try:
                    cursor.execute("INSERT INTO korisnici VALUES (?, ?, ?)", (nu, np, nr))
                    conn.commit()
                    st.success(f"Dodan {nu}!")
                except: st.error("Korisnik već postoji.")

    # --- SUČELJE: MEHANIČAR ---
    elif st.session_state.uloga == "mehaničar":
        st.header("🛠️ Radna lista")
        cursor.execute("SELECT id, vozilo FROM nalozi WHERE mehanicar=? AND status='Dodijeljeno'", (st.session_state.user,))
        posao = cursor.fetchone()
        
        if posao:
            st.info(f"VOZILO: {posao[1]} (Nalog #{posao[0]})")
            if 't_start' not in st.session_state:
                if st.button("▶ START RADA"):
                    st.session_state.t_start = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    st.rerun()
            else:
                st.write(f"Započeto: {st.session_state.t_start}")
                cursor.execute("SELECT id, opis FROM stavke WHERE nalog_id=?", (posao[0],))
                zavrsene = []
                for sid, opis in cursor.fetchall():
                    if st.checkbox(opis, key=f"ch_{sid}"): zavrsene.append(sid)
                if st.button("⏹ ZAVRŠI"):
                    v_stop = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    for sid in zavrsene: cursor.execute("UPDATE stavke SET zavrseno=1 WHERE id=?", (sid,))
                    cursor.execute("UPDATE nalozi SET v_start=?, v_stop=?, status='Zatvoreno' WHERE id=?", (st.session_state.t_start, v_stop, posao[0]))
                    conn.commit()
                    del st.session_state.t_start
                    st.success("Spremljeno!")
                    st.rerun()
        else: st.write("Nema dodijeljenih poslova.")