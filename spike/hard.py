from spike import *
H=[]  # (tekst, [(kat, fragment)])
def add(t, *g):
    H.append((t, [(c, t.index(f), t.index(f)+len(f)) for c,f in g]))
add("Zgłosił się Kowalski z działu księgowości.", ("PERSON","Kowalski"))
add("Pan Nowak prosi o reset hasła.", ("PERSON","Nowak"))
add("JAN KOWALSKI zalogował się do VPN", ("PERSON","JAN KOWALSKI"))
add("From: Anna Wiśniewska <anna.wisniewska@firma.pl>", ("PERSON","Anna Wiśniewska"))
add("login=jkowalski session opened for user jkowalski", )  # login: poza zakresem NER (regex/słownik)
add("Szanowna Pani Katarzyno, dziękujemy za zgłoszenie.", ("PERSON","Katarzyno"))
add("Mieszka w Katowicach przy Kwiatowej 15 m. 3.", ("ADDRESS","Katowicach przy Kwiatowej 15 m. 3"))
add("Adres: Kwiatowa 15/3, 40-001 Katowice", ("ADDRESS","Kwiatowa 15/3, 40-001 Katowice"))
add("Wysłano do Marii Kowalczyk, ul. Długa 5, Gdańsk", ("PERSON","Marii Kowalczyk"),("ADDRESS","ul. Długa 5, Gdańsk"))
add("Opiekun umowy: dr Tomasz Grabowski, tel. 600 100 200", ("PERSON","Tomasz Grabowski"))
add("Przesyłka dla Zofii Kamińskiej-Nowak została doręczona", ("PERSON","Zofii Kamińskiej-Nowak"))
add("Użytkownik Michał Zając (dział IT) zmienił hasło", ("PERSON","Michał Zając"))
add("Reklamacja złożona przez Ewę Krawczyk, osiedle Słoneczne 12 m 4, Poznań", ("PERSON","Ewę Krawczyk"),("ADDRESS","osiedle Słoneczne 12 m 4, Poznań"))
add("Jan 24 04:50:01 node pvestatd[1234]: got timeout")
add("Dec 24 06:00:11 node sshd[5]: Accepted publickey for root")
add("Hermes wysłał raport; Proxmox, Grafana, Loki i Prometheus działają")
add("Backup zakończony; operator: Wojciech Mazur, VM 105", ("PERSON","Wojciech Mazur"))
add("Biuro w Warszawie, serwerownia w Katowicach, kolokacja w Gravelines")
add("kontakt do administratora: Paweł Kozłowski, Rzeszów", ("PERSON","Paweł Kozłowski"))
if __name__=="__main__":
    ms=[Model("piitier","models/piitier/model_int8.onnx","models/piitier/tokenizer.json","models/piitier/config.json",
        {"IMIE":"PERSON","NAZWISKO":"PERSON","OSOBA":"PERSON","ADRES":"ADDRESS","KOD_POCZTOWY":"ADDRESS","MIEJSCOWOSC":"ADDRESS"}),
        Model("herbert","models/pczarnik-herbert-ner-polish-pii/onnx/model_quantized.onnx","models/pczarnik-herbert-ner-polish-pii/tokenizer.json","models/pczarnik-herbert-ner-polish-pii/config.json",{"PER":"PERSON","LOC":"ADDRESS"})]
    for m in ms:
        print("==",m.name)
        for t,g in H:
            sp=m.spans(t); got=[(c,t[a:b]) for c,a,b in sp]; want=[(c,t[a:b]) for c,a,b in g]
            ok = all(w in got for w in want); extra=[x for x in got if x not in want]
            if not ok or extra: print("  ", "MISS" if not ok else "FP  ", t[:60], "| chciane:",want,"| mamy:",got)
