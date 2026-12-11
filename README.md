# NoSQL-Project

## Administratoriaus paskyra

Seed scenarijus išvalo ir iš naujo užpildo projekto pavyzdinius duomenis. Norėdami sukurti administratoriaus paskyrą, prieš paleisdami jį nustatykite `ADMIN_EMAIL` ir `ADMIN_PASSWORD` aplinkos kintamuosius. Slaptažodis turi būti bent 6 simbolių; nesidalykite juo ir neįrašykite į repozitoriją.

PowerShell pavyzdys:

```powershell
$env:ADMIN_EMAIL = "admin@nemesk.lt"
$env:ADMIN_PASSWORD = "įrašykite-savo-saugų-slaptažodį"
.\venv\Scripts\python.exe seed.py
```

Jei šie kintamieji nenustatyti, seed sukurs įprastus demo vartotojus, bet administratoriaus paskyros nesukurs. Demo vartotojų slaptažodis yra `demo123`.
Demo paskyros: `demo@nemesk.lt`, `egle@nemesk.lt`, `tomas@nemesk.lt`, `ieva@nemesk.lt`, `mantas@nemesk.lt`, `austeja@nemesk.lt`, `lukas@nemesk.lt`, `gabija@nemesk.lt`, `paulius@nemesk.lt` ir `ruta@nemesk.lt`.

## Klubų teisės

Įprasti vartotojai klubus seka paieškos skiltyje ir klubų bei grupinių treniruočių puslapyje mato tik sekamus klubus. Naują klubą gali sukurti administratorius; grupines treniruotes ir mėnesio bei metines narystės kainas savo klube gali tvarkyti jo savininkas, o administratorius — visuose klubuose.

Registruojantis vardas ir pavardė įvedami atskirai. Paieškos skiltyje galima rasti būsimas grupines treniruotes pagal pavadinimą, miestą ar klubą, pasirinkti klubą ir registruotis į treniruotę.

## Treniruotės ir svorio ribos

Svorio įrašas ir tikslinis svoris turi būti 20–300 kg. Treniruotės trukmė gali būti nuo 0.01 iki 300 min., leidžiami ne daugiau kaip 2 skaitmenys po kablelio; įvedant taip pat priimamas kablelis. Vienam pratimui galima įvesti iki 10 serijų, kiekvienoje — 0.1–50 pakartojimų (1 skaitmuo po kablelio) ir 0–500 kg (2 skaitmenys po kablelio). Grupinės treniruotės pradžia turi būti ateityje, o vietų skaičius — sveikasis skaičius nuo 1 iki 200.