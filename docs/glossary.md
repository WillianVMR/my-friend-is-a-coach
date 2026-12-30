# Glossary of the languages

The terms of the application in English, Brazilian Portuguese and Spanish: every translator and
every reader of a translation works from it (decision D23 of [SPEC.md](SPEC.md)). The athlete
read the draft on 2026-12-23 and said to go on, so its choices stand until one is changed; a
term changed here is changed in every catalog in the same commit. The athlete read the
Portuguese of steps 2, 3 and 4 of the languages the same day and accepted each as written.
Step 5 was pushed with its Portuguese read twice by models (the blind reading back) and not yet
by the athlete, who reads it on the pull request or after; what the athlete changes goes into
the next step. Step 6 was pushed the same way on 2026-12-28, with step 5 still not read by the
athlete, and so was step 7, with steps 5 and 6 still not read. Step 8 was pushed the same way on
2026-12-29, with steps 5, 6 and 7 still not read. A row marked **?**
is one the drafter was least sure of, and the first to look at again. The translations come from a model's knowledge of the two languages, with
no outside source, and Spanish has had no reader (R443): remarks on what is said in one country
or another are for a speaker to judge.

Paths are short: `P/` is `frontend/src/pages/`, `S/` is
`frontend/src/`, `B/` is `backend/app/`. The paths in the "Where the app says it" column were
true on 2026-12-22, when the glossary was drafted, and are not kept up; those of the rows
added by steps 2 to 5 of the languages were true on 2026-12-23, and those of steps 6 and 7 on
2026-12-28. The four rows about an upload
were added that day with its page (spec 7.7), and the athlete read the page's Portuguese.
The eight rows whose path is `P/calendar/recordingWords.ts` with a line below 100 were added the same day with the
section Recording of that page (spec 4.1); the athlete has not read their Portuguese yet.
The rows under Statistics were added that day with its two sections of a bar a week (spec 4.3),
and nobody has read them yet.
The eight rows with the path of `recordingWords.ts` and a line above 100 were added on 2026-12-28
with the table of repeats on an activity's page (spec 4.1), after a blind reading of its
Portuguese by a model; the athlete has not read them yet.
The five rows from Climb to Height gained per hour were added on 2026-12-29 with the table of
climbs on that page (spec 4.1), after a blind reading of its Portuguese by a model; nobody has
read their Spanish, and the athlete has not read them yet.
The row Steep, and what the rows Altitude profile and Gradient say of a chart and of a point, were
added on 2026-12-29 with the altitude profile of that page (spec 4.1). The Portuguese and the
Spanish of its words were each read blind once by a model; the athlete has not read them yet.
The rows whose path is `P/calendar/steadyWords.ts` were added on 2026-12-29 with the section
Steady work of that page (spec 4.1), and nobody has read them yet.
The 29 rows under Statistics of the section Intensity, and the 17 after them of the section Recovery
signals, were added on 2026-12-28 and were true then; the athlete has not read them either.
The rows after those, of the pace curve, critical power and the fitted curve, were added on
2026-12-29, and the athlete has not read them yet. Nor has the athlete read the row Strength, near
the first rows under Statistics, added the same day.
The rows of step 8 of the languages were added on 2026-12-29 and were true then.
The rows whose path is `P/calendar/fuelWords.ts` were added on 2026-12-29 with the part Fuel of a
planned session's page (spec 4.1), and nobody has read them yet.
The rows of the check-in, a workout's "How it went" (spec 4.1), were added on 2026-12-29 and were
true then; the athlete has not read their Portuguese.
The rows of the two numbers that mark a workout and of the section Heat and altitude were added on
2026-12-29, and nobody has read them yet.

## 1. How the app speaks

Rules for every translator.

1. **Who is spoken to.** Portuguese says "você", Spanish says "tú". Buttons are in the
   infinitive in both ("Gerar", "Generar"); instructions in a sentence are in the
   imperative ("Importe", "Importa").
2. **Never a gendered form for the athlete.** The app does not know the athlete's gender.
   Avoid adjectives, participles and articles that would agree with the person:

   | English | Portuguese: not this | Portuguese: this | Spanish: not this | Spanish: this |
   |---|---|---|---|---|
   | You are ready to train. | Você está pronto para treinar. | Tudo certo para treinar. | Estás listo para entrenar. | Todo a punto para entrenar. |
   | Not logged in (`B/auth/session.py:34`) | Você não está logado | Entre na sua conta | No estás conectado | Inicia sesión |
   | The athlete has no window on this session's day. (`B/validation/violation.py:359`) | O atleta não tem janela no dia deste treino. | Você não tem janela no dia deste treino. | El atleta no tiene franja el día de esta sesión. | No tienes ninguna franja el día de esta sesión. |

   So: say the thing and not the person, use a verb in place of an adjective, and turn
   "the athlete" into "you". Words that do not change ("disponível", "disponible") are fine.
3. **Agreement with things is normal, and must be right.** "Treino" is masculine, "sesión",
   "atividade" and "actividad" are feminine. One English word ("Planned", "Done") may need
   two forms: check what it stands beside. FTP, LTHR and CSS
   take the masculine here ("o FTP", "el FTP"), as they are mostly said.
4. **Plain words, short sentences, sentence case**, as in English: only the first word of a
   heading or button has a capital. Weekdays and months take small letters inside a sentence.
5. **No praise, no blame, no exclamation marks.** A missed session is "Missed", and the
   sentence says what the plan does about it.
6. **Stay as they are in every language:** FTP, LTHR, CSS, HRV, VO2max, TSS if used, W, bpm,
   km, m, min, h, s, Intervals.icu, Garmin, Zwift, Strava, Google Calendar, Ironman, and the
   app's name, My Friend Is a Coach.
7. **Numbers.** Shown and typed with a decimal comma in Portuguese and Spanish ("43,2"; a
   CSS of "1:40,5"): a field reads a comma as the decimal mark and refuses a point, the
   mirror of the English rule. So a translated hint must name the comma: "Decimals with a
   point, like 1.5." (`P/settings/decimalHintWords.ts:12`) becomes "Decimais com vírgula, como
   1,5." and "Decimales con coma, como 1,5.". Thousands with a point in Portuguese
   ("1.500 m"); in Spanish four figures usually go without ("1500 m"), but the refusals of an
   event's distance say "1.000 km" (question 63). Paces keep the colon
   ("4:05/km", "1:40/100 m"). Typed numbers follow the language since step 7 for a CSS and
   for the pace of a marker goal, and since step 8 for an event's distance, a triathlon's legs
   and the weekly hours, each with a hint that names the comma. The load of a week's brief on
   Planning is a number field, whose mark is the browser's (question 56). One thing never
   follows the language: the workout text sent to Intervals.icu, which is its syntax.
8. **One term, one translation.** Where the English keeps two words apart, so do both
   languages: Missed and Skipped, Generate again and Make again, Undo and Revert, load and
   fitness, a target and a goal (except in Spanish, see the row Goal).
9. **"Trainer" is the machine, "coach" is the one who advises.** In Portuguese "rolo" and
   "treinador", in Spanish "rodillo" and "entrenador": never mix them.
10. **Say only what the English says.** Only the athlete confirms a threshold; the app
    proposes. "Our" is the app's own number, beside Intervals.icu's. A number, a "not yet"
    or an "at most" is never softened or dropped.
11. **Keep full stops as they are.** Some server sentences end without one because the
    screen adds it.
12. **A sentence that names a screen, section or button** uses its translated name exactly
    as this glossary gives it. Where the name of a button is the subject of the sentence it
    stands in quotation marks: “Gerar” cria a semana, «Generar» crea la semana. As a verb
    that tells what to do it takes none: "Gere de novo", "Genera de nuevo". A section with the
    name of a site is called a section: "na seção Intervals.icu, acima", "en la sección
    Intervals.icu, más arriba", or the reader goes to the site.
13. **Whole sentences, not pieces.** Lists use "e" / "y" ("e" before an i sound in Spanish),
    without a comma before it. Plurals and articles joined to prepositions ("na bike", "no
    treino", "del plan") need the whole phrase.

## 2. The terms

### The athlete's numbers

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Load | "Load" `P/calendar/summaryWords.ts:13` | Carga | Carga | Same word everywhere: planned load, target load, the week's load. |
| Fitness | "Fitness" `P/calendar/summaryWords.ts:17` | Condicionamento | Condición física | **?** PT: some keep "fitness" or say CTL. Never "forma": that is Form. ES: "estado físico" is also used; "estado de forma" would clash with Form. |
| Fatigue | "Fatigue" `P/calendar/summaryWords.ts:18` | Fadiga | Fatiga |  |
| Form | "Form" `P/calendar/summaryWords.ts:19` | Forma | Forma | Fitness less fatigue. Everyday "estar em forma" / "estar en forma" means fitness, so never use "forma" for Fitness. |
| Ramp | "Ramp" `P/statistics/fitnessWords.ts:15` | Rampa | Rampa | **?** How much fitness changes in a week. The English "ramp rate" and "taxa de rampa" / "tasa de rampa" are also used. "Progressão" is kept for Progression. |
| The limit on fitness gain (the ramp limit) | "the limit on fitness gain" `P/planning/planWords.ts:97` | Limite de ganho de condicionamento | Límite de aumento de la condición física | **?** What set a target load. ES: "límite de mejora de la condición física" weighed; fitness here is a number, so it goes up. The English no longer says "ramp" there. |
| Reference load | "Reference load" `P/planning/madeFromWords.ts:23` | Carga de referência | Carga de referencia |  |
| Unit of stress | "the training day as the unit of stress" `B/words/catalogs/sources.yaml:133` | Unidade de estresse | Unidad de estrés | "Carga" weighed: it is Load. |
| Fitness before the week | "Fitness before the week" `P/planning/madeFromWords.ts:24` | Condicionamento antes da semana | Condición física antes de la semana |  |
| Series up to / Bike series up to (the daily loads read) | "Series up to" `P/planning/madeFromWords.ts:26` | Histórico de carga até / Histórico de carga da bike até | Historial de carga hasta / Historial de carga de la bici hasta | **?** With none: "Nenhum histórico" / "Ningún historial". "Série" / "serie" alone reads as a set of repeats, and "série de cargas" / "serie de cargas" still did. |
| Raise (of the load) | "with no raise for that one week" `B/words/catalogs/generate.yaml:69` | Aumento | Aumento |  |
| Normalized power | "Normalized power" `P/ActivityPage.tsx:309` | Potência normalizada | Potencia normalizada | "NP" is common in speech; the screen writes it in full. |
| Heart rate | "Heart rate at or below" `P/calendar/Steps.tsx:106` | Frequência cardíaca (FC) | Frecuencia cardíaca (FC) | In full in sentences, "FC" in tables. The unit stays bpm. |
| Beats (below LTHR) | "5 beats" `P/calendar/Steps.tsx:81` | Batimentos | Latidos | "5 batimentos abaixo do LTHR". ES: "pulsaciones" is as common. "Beats per minute" has a row of its own. |
| Pace | "Pace" `P/ActivityPage.tsx:287` | Ritmo | Ritmo | **?** PT: runners say "pace" at least as often. "Ritmo" picked because it also serves the swim and "ritmo de prova". |
| A pace and 10 seconds | "at the fastest 100 m training pace and 10 seconds" `B/words/catalogs/sources.yaml:92` | O ritmo, acrescido de 10 segundos | El ritmo, con 10 segundos añadidos | The pace plus the seconds. "E" / "y" weighed, and "mais" / "más", which stood twice in one line. |
| Grade-adjusted pace | "Grade-adjusted pace" `P/ActivityPage.tsx:291` | Ritmo ajustado à inclinação | Ritmo ajustado a la pendiente | "GAP" is also said. ES: "ajustado al desnivel" is an option. |
| Grade factor | "Grade factor" `P/statistics/gradeAdjustedPaceCheckWords.ts:38` | Fator de inclinação | Factor de pendiente | Follows Gradient. |
| Heart-rate load | "The constant of the heart-rate load" `P/settings/ProfileSection.tsx:208` | Carga por frequência cardíaca | Carga por frecuencia cardíaca | "Carga por ritmo" for load from pace. |
| From pace, from heart rate (whose load) | "Intervals.icu, from pace" `P/statistics/runsAndSwimsCheckWords.ts:42` | Por ritmo, por frequência cardíaca | Por ritmo, por frecuencia cardíaca | Follows Heart-rate load. "A partir do ritmo" / "a partir del ritmo" weighed. |
| Weighting (of a heart-rate load) | "also needs your weighting" `P/calendar/uploadWords.ts:8` | Ponderação | Ponderación | Settings' "Heart-rate weighting" is "Ponderação da frequência cardíaca" / "Ponderación de la frecuencia cardíaca". |
| Our load / Our loads | "Our loads" `P/calendar/Summary.tsx:106` | Nossa carga / Nossas cargas | Nuestra carga / Nuestras cargas | "Our" is the app, against Intervals.icu's number. |
| Ours (the head of a column) | "Ours" `P/statistics/checksWords.ts:25` | Nosso valor | Nuestro valor | **?** Beside a column named Intervals.icu. "Nosso" / "nuestro" alone weighed (section 4). |
| Points (of load) | "or … points" `P/statistics/checksWords.ts:44` | Pontos | Puntos | The number is the server's. |
| Worked out here | "Worked out here" `P/calendar/summaryWords.ts:15` | Calculadas aqui | Calculadas aquí | **?** How many of the week's loads are ours: agrees with "cargas". "Nossas cargas" / "Nuestras cargas" is the row above. |
| Our arithmetic, our reading | "by our arithmetic" `B/words/catalogs/sources.yaml:125` | Cálculo nosso, leitura nossa | Cálculo nuestro, lectura nuestra | "Our" is the app, as in Our load. |
| The reader's arithmetic (from a study) | "the reader's arithmetic from its tables" `B/words/catalogs/sources.yaml:151` | Cálculo de quem leu o estudo a partir das tabelas dele | Cálculo de quien leyó el estudio a partir de sus tablas | **?** "Cálculo do leitor" / "cálculo del lector" weighed: on the screen the reader is the athlete (section 4). |
| Worked out (a number) | "so the ride's range of power is not worked out." `B/words/catalogs/race_day.yaml:14` | Calculado / Calculada | Calculado / Calculada | Agrees with the number: "Não calculada" (faixa), "No calculado" (rango). |
| Its own (of Intervals.icu) | "with its own FTP" `P/calendar/activityPageWords.ts:12` | O próprio FTP | Su propio FTP | PT: "seu próprio FTP" would read as yours. The athlete's own is "seu próprio" / "tu propio". |
| Yours (whose a threshold is) | ", yours" `P/calendar/activityPageWords.ts:116` | , o seu; of a maximum heart rate, a sua | , el tuyo; of a maximum heart rate, la tuya | **?** Worded by the row it stands in. PT: ", seu" weighed. |
| Numbers (a group of figures, for a screen reader) | "Numbers" `P/calendar/sharedCalendarWords.ts:18` | Números | Números |  |
| Moving time | "Moving time" `P/calendar/activityPageWords.ts:92` | Tempo em movimento | Tiempo en movimiento |  |
| Start to finish | "Start to finish" `P/calendar/activityPageWords.ts:93` | Do início ao fim | De principio a fin | **?** The name of a time. "Tempo total" / "Tiempo total" weighed. |
| Distance | "Distance" `P/calendar/activityPageWords.ts:94` | Distância | Distancia |  |
| Recorded distance; distance with our factor | "Loads on the recorded distance" `P/statistics/gradeAdjustedPaceCheckWords.ts:19` | Distância registrada; distância ajustada pelo nosso fator | Distancia registrada; distancia ajustada por nuestro factor | The factor is Grade factor. "Distância gravada", "distância com nosso fator" / "distancia grabada", "distancia con nuestro factor" weighed. |
| Miles | "at least four runs of 18 miles or more" `B/words/catalogs/sources.yaml:107` | Milhas; "1,2 milha" | Millas; "1,2 millas" | PT: the singular below two. |
| Average heart rate | "Average heart rate" `P/calendar/activityPageWords.ts:97` | Frequência cardíaca média | Frecuencia cardíaca media |  |
| Average power | "Average power" `P/calendar/activityPageWords.ts:98` | Potência média | Potencia media |  |
| Power | "Power" `P/calendar/recordingWords.ts:8` | Potência | Potencia |  |
| Race power | "at half distance race power" `B/words/catalogs/templates.yaml:137` | Potência de prova | Potencia de competición | Follows Race pace. |
| Highest / Fastest (of the seconds a point stands for) | "highest 312 W" `P/calendar/recordingWords.ts:14` | máxima 312 W / mais rápido 4:05/km | máxima 312 W / más rápido 4:05/km | Agrees with power and heart rate, feminine, and with pace, masculine. |
| Altitude | "Altitude" `P/calendar/recordingWords.ts:11` | Altitude | Altitud |  |
| Mean altitude | "Mean altitude" `P/calendar/conditionsWords.ts:22` | Altitude média | Altitud media | Of a whole workout, in m. |
| Temperature | "Temperature" `P/calendar/conditionsWords.ts:16` | Temperatura | Temperatura | In °C. Whose it is follows a comma: by the device, "segundo o dispositivo" / "según el dispositivo"; as you typed, "como você digitou" / "como la escribiste". |
| Weather record | "by the weather record" `P/calendar/conditionsWords.ts:18` | Registro meteorológico | Registro meteorológico | PT: "registro do tempo" weighed: it reads as a record of time. Not Recording, which is also "registro". |
| Count a session as hot from (the athlete's number) | "Count a session as hot from, °C" `P/settings/profileWords.ts:21` | Treino no calor a partir de | Entrenamiento con calor desde | **?** Set in the profile. Follows Hot. In a sentence, "conta como treino no calor" / "cuenta como entrenamiento con calor". |
| Count a session as at altitude from (the athlete's number) | "Count a session as at altitude from, m" `P/settings/profileWords.ts:22` | Treino em altitude a partir de | Entrenamiento en altitud desde | As the row above. |
| The number you set (that marks a workout) | "the number you set in Settings" `P/calendar/conditionsWords.ts:29` | O valor que você definiu | El valor que definiste | **?** "Número" weighed: "valor" is what a threshold has too. |
| Power curve | "Left out of the power curve" `P/calendar/activityPageWords.ts:193` | Curva de potência | Curva de potencia | **?** The sentence ends "conta como ausência de potência" / "cuenta como ausencia de potencia": "zero de potência" / "potencia cero" says a number the English does not. |
| Steady work | "Steady work" `P/calendar/steadyWords.ts:9` | Trabalho constante | Trabajo constante | **?** The heading of the part, of a ride at an even power. "Constant" is the power, not the athlete's habit. The part measured: "a parte constante" / "la parte constante"; "not steady enough": "não foi constante o bastante" / "no fue lo bastante constante". |
| Steady (a pace, a ride) | "at a steady pace" `B/words/catalogs/templates.yaml:154` | Constante | Constante | As Steady work. |
| Decoupling | "Decoupling: how much the power" `P/calendar/steadyWords.ts:16` | Desacoplamento | Desacoplamiento | **?** How far power over heart rate changed from one half to the other. Always with its sentence of what it is: the word alone says little. |
| Power to heart rate | "Power to heart rate fell by" `P/calendar/steadyWords.ts:12` | A relação entre potência e frequência cardíaca | La relación entre potencia y frecuencia cardíaca | One divided by the other. "Fell" / "rose": "caiu" / "subiu", "bajó" / "subió". |
| First half / Second half (of the steady part) | "from the first half to the second" `P/calendar/steadyWords.ts:12` | Primeira metade / Segunda metade | Primera mitad / Segunda mitad | Feminine in both. In the table the head is "Half", "Metade" / "Mitad", and its rows "Primeira" / "Segunda", "Primera" / "Segunda". |
| Starts from (a load) | "starts from" `P/planning/reportBlockWords.tsx:38` | Parte de | Parte de | The server says it of the same load: "toda semana parte da carga já feita". |
| To catch up | "Nothing is added to catch up" `B/words/catalogs/report.yaml:7` | Para compensar | Para compensar | **?** "Recuperar" weighed: it clashes with Recovery and with a session made up. |
| Worked out as usual | "is worked out as usual" `B/words/catalogs/report.yaml:10` | Calculada normalmente | Se calcula con normalidad | **?** Of a load. "Como sempre" / "como siempre" weighed. |
| Not known yet (a load) | "Not known yet of a target" `P/planning/reportBlockWords.tsx:125` | Ainda desconhecida | Aún desconocida | "Ainda não conhecida" / "aún no conocida" weighed. With a target: "Carga ainda desconhecida; alvo de …" / "Carga aún desconocida; objetivo de …". |
| … on Sunday (a figure) | "Fitness on Sunday" `P/planning/previewWords.ts:30` | … no domingo | … el domingo | Of fitness, fatigue and form at the end of a week. |
| Best twenty minutes | "from your best twenty minutes" `B/words/catalogs/report.yaml:29` | Melhores vinte minutos | Mejores veinte minutos |  |
| Best effort | "best 3- to 15-minute efforts" `B/words/catalogs/proposals.yaml:7` | Melhor esforço | Mejor esfuerzo | As the weekly report says it. |
| Time trial; time to exhaustion | "no distribution was better for time trials, time to exhaustion" `B/words/catalogs/sources.yaml:29` | Contrarrelógio; tempo até a exaustão | Contrarreloj; tiempo hasta el agotamiento |  |
| As hard as you could hold for that long / that distance | "as hard as you could hold" `B/words/catalogs/proposals.yaml:7` | Na maior intensidade que você conseguia manter por esse tempo / por essa distância | A la mayor intensidad que podías mantener durante ese tiempo / en esa distancia | **?** "Tão forte quanto" / "tan fuerte como" weighed. |
| Alike hard | "swum alike hard" `B/words/catalogs/proposals.yaml:44` | Com a mesma intensidade | Con la misma intensidad |  |
| All-out | "An all-out 400 m" `P/settings/thresholdsSectionWords.tsx:163` | Na intensidade máxima | A la máxima intensidad | "A fundo" / "a tope" weighed. |
| Critical power | "critical power" `P/settings/whatTrainingShowsWords.tsx:95` | Potência crítica | Potencia crítica |  |
| Trainer power | "trainer power" `P/settings/whatTrainingShowsWords.tsx:57` | Potência medida no rolo | Potencia medida en el rodillo | "Potência do rolo" / "potencia del rodillo" reads as the machine's. |
| Prescribed (power) | "power is only prescribed there" `P/settings/thresholdsSectionWords.tsx:19` | Prescrita | Se prescribe | "Indicada" weighed. |
| Shorter efforts | "From shorter efforts" `P/settings/whatTrainingShowsWords.tsx:112` | Esforços mais curtos | Esfuerzos más cortos |  |
| Furthest distance | "Your furthest distance" `P/settings/whatTrainingShowsWords.tsx:336` | Maior distância | Mayor distancia | In Portuguese and Spanish the line adds "in each duration". |
| Hills (corrected for) | "corrected for hills" `B/words/catalogs/proposals.yaml:27` | Subidas e descidas | Subidas y bajadas | **?** "Ladeiras" / "cuestas" weighed. |
| Altitude profile | "with an altitude profile" `B/words/catalogs/proposals.yaml:12` | Perfil de altitude | Perfil de altitud | Also the chart of an activity's altitude over distance, "Altitude profile" in `P/calendar/recordingWords.ts`. |
| Steep (of a road) | "where the road is steeper" `P/calendar/recordingWords.ts:36` | Íngreme | Empinado | Of a line on a chart: "inclinada" / "se inclina". |
| Climb / Climbs (of a road) | "Climbs" `P/calendar/recordingWords.ts:224` | Subida / Subidas | Subida / Subidas | A stretch of road, one row of a table. Of a heart rate say what rises: "a subida da FC". |
| Length (of a climb) | "Length" `P/calendar/recordingWords.ts:228` | Extensão | Longitud | The head of a column. Not Distance, which is the whole activity's. |
| Height gained | "Height gained" `P/calendar/recordingWords.ts:229` | Ganho de altitude | Desnivel | From a climb's start to its top. |
| Gradient | "Gradient" `P/calendar/recordingWords.ts:230` | Inclinação | Pendiente | Of a climb, an average: "inclinação média" / "pendiente media" in a sentence. Also at one point of a recording, where it is no average of a climb. |
| Height gained per hour | "Height gained per hour" `P/calendar/recordingWords.ts:232` | Ganho de altitude por hora | Desnivel por hora | Follows Height gained. In m/h. |
| Route | "Route" `P/calendar/recordingWords.ts:336` | Percurso | Recorrido | The line of a workout outdoors, on a map, or on a virtual road, a shape with no map. |
| Map (of a route) | "The route on a map" `P/calendar/recordingWords.ts:355` | Mapa | Mapa | OpenStreetMap's, under the line. Its "pictures", never "tiles": "imagens" / "imágenes". |
| Zoom in / Zoom out | "Zoom in" `P/calendar/recordingWords.ts:358` | Aproximar / Afastar | Acercar / Alejar | The names of the map's two buttons. |
| Start (of a route) | "Start" `P/calendar/recordingWords.ts:337` | Início | Inicio | Beside its mark on the line. As Start of a session. |
| Finish (of a route) | "Finish" `P/calendar/recordingWords.ts:338` | Fim | Fin | Beside its mark on the line. As End of a window. |
| Virtual road (of a route) | "The road is a virtual one" `P/calendar/recordingWords.ts:349` | Percurso virtual | Recorrido virtual | Zwift's and others'. The road is the route here, as in Altitude profile. |
| Worked out again (a load) | "is worked out again" `P/settings/thresholdsSectionWords.tsx:198` | Recalculada | Se vuelve a calcular | "Calculada de novo" / "recalculada" weighed. |
| Constant (of a load) | "The constant of the heart-rate load" `P/settings/profileWords.ts:19` | Constante | Constante |  |
| Beats per minute | "beats per minute" `B/words/catalogs/thresholds.yaml:11` | Batimentos por minuto | Latidos por minuto | In a sentence and in a field's name; beside a figure the unit is bpm. As Beats. |
| Watts | "whole number of watts" `B/words/catalogs/thresholds.yaml:23` | Watts | Vatios | ES: "watts" is said in Latin America. |
| Two digits of seconds | "two digits of seconds" `B/words/catalogs/thresholds.yaml:71` | Dois dígitos de segundos | Dos dígitos de segundos | **?** ES: "cifras" weighed. |
| With a half second | "with a half second" `B/words/catalogs/thresholds.yaml:74` | Com meio segundo | Con medio segundo |  |
| Add up to (hours) | "The windows add up to" `P/settings/availabilityWords.ts:37` | Somam | Suman | "Totalizam" / "totalizan" weighed. |
| At most (before a number, or after a label) | "At most … sessions a day" `P/settings/availabilityWords.ts:30` | No máximo | Como máximo | "No máximo 2 treinos por dia" / "Como máximo 2 sesiones por día"; as a field's name, "Treinos por dia, no máximo" / "Sesiones por día, como máximo". |
| Half hours (how a number is typed) | "in half hours" `B/words/catalogs/availability.yaml:5` | De meia em meia hora | De media en media hora | **?** "Em meias horas" / "en medias horas" weighed. The hint of the weekly hours says the same. |

### Thresholds and zones

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Threshold | "Thresholds" `P/settings/sections.ts:11` | Limiar (plural: limiares) | Umbral (plural: umbrales) |  |
| Threshold work | "frequent threshold work" `B/words/catalogs/methodologies.yaml:34` | Esforços de limiar | Trabajo de umbral | **?** PT: "trabalho de limiar" weighed. Follows Work (a step). |
| Lactate control | "without lactate control" `B/words/catalogs/methodologies.yaml:34` | Controle de lactato | Control de lactato |  |
| Held (lactate, in a study) | "held 2.6 to 3.0 mmol/L" `B/words/catalogs/sources.yaml:145` | Manteve | Mantuvo |  |
| Steady state (of lactate) | "as at the steady state" `B/words/catalogs/sources.yaml:154` | Estado estável | Estado estable | **?** PT: "máxima fase estável" weighed: it is the term for the maximal one (section 4). |
| Threshold pace | "Threshold pace" `P/settings/thresholdWords.ts:26` | Ritmo de limiar | Ritmo umbral | PT: "pace de limiar" is also said; follows Pace. ES: "ritmo de umbral" too. |
| Threshold heart rate; threshold run pace | "of threshold heart rate for a race of 5 to 8 hours" `B/words/catalogs/sources.yaml:89` | Frequência cardíaca de limiar; ritmo de limiar da corrida | Frecuencia cardíaca umbral; ritmo umbral de la carrera a pie | Follows Threshold pace. |
| Ventilatory, aerobic threshold | "near the first ventilatory threshold" `B/words/catalogs/sources.yaml:86` | Limiar ventilatório, aeróbico | Umbral ventilatorio, aeróbico |  |
| Threshold speed | "threshold speed" `P/calendar/Steps.tsx:68` | Velocidade de limiar | Velocidad umbral | Percentages are of the speed, not of the pace: do not swap the two. |
| Maximum heart rate | "Maximum heart rate" `P/settings/thresholdWords.ts:25` | Frequência cardíaca máxima | Frecuencia cardíaca máxima | "FC máx." in narrow cells. |
| Heart rate ceiling | "Heart rate ceiling" `P/RaceDayPage.tsx:203` | Teto de frequência cardíaca | Techo de frecuencia cardíaca | "Limite" / "límite" is plainer, but the app uses limit for other things. |
| Easing off | "if easing off does not bring it back under" `B/words/catalogs/templates.yaml:131` | Diminuir a intensidade | Bajar la intensidad | **?** PT: "aliviar o ritmo" weighed. |
| Power equivalent | "Power equivalent" `P/RaceDayPage.tsx:198` | Equivalente em potência | Equivalente en potencia | Also sent to the watch in a race leg. |
| Cut at (the top of a range) | "is level 4 cut at 1.00" `B/words/catalogs/sources.yaml:23` | Limitado a | Limitado a | "Cortado em" / "cortado en" was the first choice, and is less plain. |
| Low / Moderate / High (intensity) | "Low" `P/calendar/Intensity.tsx:8` | Baixa / Moderada / Alta | Baja / Moderada / Alta | Feminine: they agree with "intensidade" / "intensidad". |
| The moderate target | "the moderate target" `B/words/catalogs/sources.yaml:11` | O alvo da intensidade moderada | El objetivo de la intensidad moderada | Of a share. Not "a zona de intensidade moderada" / "la zona de intensidad moderada": other notes number their zones. |
| Aim / Least / Most | "Aim" `P/settings/MethodologySection.tsx:600` | Alvo / Mínimo / Máximo | Objetivo / Mínimo / Máximo | Least and Most are the columns of a table of shares too. |
| Range (of a target) | "Range" `P/RaceDayPage.tsx:193` | Faixa | Rango | "Usual range": "faixa habitual" / "rango habitual". |
| Target load | "Target load" `P/planning/WeekSection.tsx:252` | Carga-alvo | Carga objetivo |  |
| Share (of time in each zone) | "the methodology's shares of time in each zone" `B/words/catalogs/week.yaml:15` | Proporção (plural: proporções) | Proporción (plural: proporciones) | "Parte" and "parcela" / "parte" weighed. The share of a sport in the split has a row of its own. |
| Low's lower bound, moderate's upper bound | "low's lower bound, moderate's upper bound" `B/words/catalogs/sources.yaml:139` | O limite inferior da proporção de intensidade baixa, o limite superior da proporção de intensidade moderada | El límite inferior de la proporción de intensidad baja, el límite superior de la proporción de intensidad moderada | The least and the most of a share of the week. With "zona" it read as where a zone begins and ends. |
| Share, fraction (of FTP, of speed) | "race power as a share of FTP" `B/words/catalogs/sources.yaml:95` | Proporção, fração | Proporción, fracción | "Percentual" / "porcentaje" is the split's. |
| Shares of the week | "Shares of the week" `P/settings/methodologyWords.tsx:51` | Proporções da semana | Proporciones de la semana | The caption of a table. "Proporções do tempo da semana" weighed. |
| May miss by up to (a share) | "each share may miss by up to" `P/settings/methodologyWords.tsx:54` | Pode ficar até … fora dos seus limites | Puede quedar hasta … fuera de sus límites | Under its least or over its most. "Pode se desviar em até" / "puede desviarse hasta" was the first choice, and does not say from what. |
| As little as possible in between | "as little as possible in between" `B/words/catalogs/methodologies.yaml:28` | O mínimo possível entre as duas | Lo mínimo posible entre las dos | Between low and high intensity. |
| Estimate (ours) | "from our estimate" `P/settings/thresholdWords.ts:76` | Estimativa | Estimación | "Our estimate": "nossa estimativa" / "nuestra estimación". |
| Proposal (of a threshold) | "An FTP proposal stands" `B/adaptation/weekly.py:442` | Proposta | Propuesta | A proposal "stands": "há uma proposta" / "hay una propuesta", never word for word. |
| In force | "in force" `P/settings/GoalSection.tsx:67` | Em vigor | Vigente | Of a threshold or a goal. Where English says "now in force" of an event or a goal that changed: "atual" / "actual". "That holds on that day": "em vigor nesse dia" / "vigente ese día". |
| FTP, CSS, LTHR or threshold pace used | "FTP used" `P/calendar/activityPageWords.ts:103` | FTP usado, CSS usado, LTHR usado, Ritmo de limiar usado | FTP usado, CSS usado, LTHR usado, Ritmo umbral usado | What a load was worked out with. Of a heart rate: "usada" in both. |
| Resting heart rate | "Resting heart rate used" `P/calendar/activityPageWords.ts:108` | Frequência cardíaca em repouso | Frecuencia cardíaca en reposo |  |
| Not set (a threshold) | "The FTP is not set" `B/words/catalogs/race_day.yaml:14` | Não está definido | No está definido | The verb of the button is "Definir" in both. Alone in a row: "Sem valor definido" / "Sin valor definido", which agrees with nothing. |
| In / below / above the range | "in the range" `P/calendar/intensityWords.ts:13` | Dentro / abaixo / acima da faixa | Dentro / por debajo / por encima del rango | PT: "na faixa" weighed. |
| From (a share or an offset) | "From" `P/calendar/raceDayWords.ts:53` | A partir de | A partir de | **?** The name of the figure a race's range comes from. "Origem" / "Origen" weighed; "De" says too little alone. |
| The ceiling has no beats | "so the ceiling has no beats" `B/words/catalogs/sessions.yaml:46` | O teto não tem valor em batimentos | El techo no tiene valor en latidos |  |
| Snapshot (of a session's thresholds) | "The session's snapshot holds no threshold" `B/words/catalogs/rules.yaml:230` | Os limiares guardados com o treino | Los umbrales guardados con la sesión | **?** Said by what it is. "Cópia" / "copia" weighed. |
| Anchor (of a step) | "no threshold for this step's anchor" `B/words/catalogs/rules.yaml:230` | Limiar de referência | Umbral de referencia | **?** The threshold a target is worked out from. "Âncora" / "ancla" weighed. |
| The anchor css | "the anchor css of every swim target" `B/words/catalogs/sources.yaml:71` | O limiar de referência css | El umbral de referencia css | Follows Anchor. `css` is the field's name, in small letters. |
| Low / high end (of a target) | "The low end of this step's target" `B/words/catalogs/rules.yaml:233` | Limite inferior / superior | Límite inferior / superior | **?** "Extremo" weighed in both. |
| Faster / slower end (of a pace target) | "The faster end of this step's pace target" `B/words/catalogs/rules.yaml:251` | Limite mais rápido / mais lento | Límite más rápido / más lento | For a pace, never inferior or superior: a faster pace is a lower number. |
| Just faster than / just under (a threshold) | "just faster than threshold pace" `B/words/catalogs/templates.yaml:151` | Só um pouco mais rápido que / logo abaixo de | Solo un poco más rápido que / justo por debajo de | **?** Of a pace: "logo acima" weighed. Just above: "logo acima de" / "justo por encima de". |
| Sane bounds | "inside sane bounds" `B/words/catalogs/rules.yaml:275` | Limites razoáveis | Límites razonables | **?** "Plausíveis" / "sensatos" weighed. |
| Proposed (a threshold's value) | "FTP proposed" `P/planning/reportBlockWords.tsx:43` | Proposto | Propuesto | Agrees with FTP, CSS and "ritmo", all masculine. Beside it, "em vigor" / "vigente". |
| Thresholds applied (a change) | "Thresholds applied" `P/planning/historyWords.ts:114` | Limiares aplicados | Umbrales aplicados | The button is "Aplicar os limiares" / "Aplicar los umbrales". |
| Time in the zones | "Time in the zones" `P/planning/previewWords.ts:34` | Tempo nas zonas | Tiempo en las zonas | "Por zona" weighed: it says each zone's. |
| Comes from (a threshold) | "This FTP comes from" `B/words/catalogs/proposals.yaml:7` | Vem de | Proviene de | ES: "sale de" weighed. |
| It assumes | "It assumes each" `B/words/catalogs/proposals.yaml:7` | Ele presume que | Da por supuesto que | **?** PT: "supõe", "pressupõe" weighed. ES: "supone que" also means that it entails. |
| Point to (a power, a speed, a pace) | "the power they point to" `B/words/catalogs/proposals.yaml:7` | Indicam | Indican | "Apontam para" / "apuntan a" weighed. |
| Too high or too low | "it can be too high or too low" `B/words/catalogs/proposals.yaml:7` | Alto demais ou baixo demais | Demasiado alto o demasiado bajo |  |
| Too slow or too fast | "it can be too slow or too fast" `B/words/catalogs/proposals.yaml:27` | Lento demais ou rápido demais | Demasiado lento o demasiado rápido |  |
| So there is no … to propose | "so there is no pace to propose" `B/words/catalogs/proposals.yaml:12` | Por isso não há … para propor | Por eso no hay ningún … que proponer |  |
| Hold from a day (a threshold) | "cannot hold from a day" `B/words/catalogs/thresholds.yaml:40` | Entrar em vigor em | Entrar en vigor en | **?** "Valer a partir de" / "regir desde" weighed. |
| Holds from (a field) / What held before | "Holds from" `P/settings/thresholdsSectionWords.tsx:58` | Em vigor a partir de / O que estava em vigor antes | Vigente a partir de / Lo que estaba vigente antes | "Em vigor desde" / "vigente desde" says that it holds already. |
| Holding since (a value) | "holding since" `P/statistics/thresholdsOverTimeWords.tsx:43` | Em vigor desde | Vigente desde | "Válido desde" weighed in both. |
| Typed by hand (a value) | "typed by hand" `P/settings/thresholdWords.ts:178` | Valor digitado à mão | Valor introducido a mano | ES: "escrito a mano" weighed. |
| Source (of a threshold's value) | "Source" `P/statistics/thresholdsOverTimeWords.tsx:32` | Origem | Origen | "Fonte" / "fuente" weighed. |
| Confirmed on | "Confirmed on" `P/statistics/thresholdsOverTimeWords.tsx:38` | Confirmado em | Confirmado el | The head of a column of days. "Data de confirmação" / "fecha de confirmación" weighed. |
| Taken over (a value from Intervals.icu) | "Nothing is taken over until you confirm it" `P/settings/thresholdsSectionWords.tsx:63` | Adotado | Se adopta | "Copiado" / "se copia" weighed. |
| Nothing to take | "There is nothing to take" `P/settings/whatTrainingShowsWords.tsx:416` | Nada para adotar | Nada que adoptar | As Taken over. |
| Intervals.icu holds | "What Intervals.icu holds" `P/settings/thresholdsSectionWords.tsx:61` | Tem | Tiene | "Guarda" is said of the FTP that Zwift and Intervals.icu each keep. |
| Look it up at (Intervals.icu) | "Look it up at Intervals.icu" `P/settings/thresholdsSectionWords.tsx:64` | Consultar no | Consultar en |  |
| Use this (a value) | "Use this" `P/settings/thresholdsSectionWords.tsx:69` | Usar este valor | Usar este valor | "Usar este" weighed. |
| From … to … (bounds) | "from 2:30 to 10:00" `P/settings/thresholdWords.ts:203` | De … a … | De … a … |  |
| Test time | "A test time" `B/words/catalogs/thresholds.yaml:77` | Tempo de teste | Tiempo de test | ES: never "prueba", which is the race. |
| Timed | "timed on the same day" `P/settings/thresholdsSectionWords.tsx:163` | Cronometrados | Cronometrados |  |
| Cross-check, check against | "The efforts behind the cross-check" `P/settings/whatTrainingShowsWords.tsx:100` | Verificação, verificar | Comprobación, comprobar |  |
| Supports (an estimate) | "That supports it" `P/settings/whatTrainingShowsWords.tsx:97` | Sustenta | Respalda | "Confirma" weighed: only the athlete confirms. |
| Behind it (the efforts, the laps) | "The best efforts behind it" `P/settings/whatTrainingShowsWords.tsx:335` | Em que se baseia | En los que se basa | "Por trás de" / "detrás de" weighed. ES agrees: "en las que se basa" of laps. |
| Against (a value) | "against your FTP" `P/settings/whatTrainingShowsWords.tsx:121` | A diferença em relação a | La diferencia respecto a | "Frente a" weighed. |
| In line with (a value) | "in line with" `P/settings/whatTrainingShowsWords.tsx:121` | Condiz com | Concuerda con | "Em linha com" / "en línea con" weighed. |
| Agrees with (a number of Intervals.icu's) | "Rides that agree with Intervals.icu" `P/statistics/ridesCheckWords.ts:27` | Condiz com | Concuerda con | **?** In every data check. "Coincidir" weighed in both: it would say equal (section 4). |
| Within 2% | "within 2%" `P/settings/whatTrainingShowsWords.tsx:258` | A diferença não passa de 2% | La diferencia no pasa del 2 % | "Dentro de 2%" / "dentro del 2 %" weighed. |
| Within (a tolerance, in a data check) | "Within …" `P/statistics/checksWords.ts:32` | Diferença de até … ; "com diferença de até …" | Diferencia de hasta (un) … ; "con una diferencia de hasta (un) …" | "Dentro de" weighed in both. ES: "un" before a percent only. |
| Outside the tolerance; outside a tolerance | "Rides outside the tolerance" `P/statistics/ridesCheckWords.ts:32` | Fora da tolerância; fora de alguma tolerância | Fuera de la tolerancia; fuera de alguna tolerancia | The second is the grade-adjusted pace's, which has more than one. "Fora do limite" / "fuera del margen" weighed. |
| In time per kilometre / per 100 m | "in time per kilometre" `P/settings/whatTrainingShowsWords.tsx:418` | No tempo por quilômetro / por 100 m | En el tiempo por kilómetro / por 100 m |  |
| May bring one / raise it / change it | "and may bring one" `P/settings/whatTrainingShowsWords.tsx:64` | Pode trazer / aumentar / alterar | Puede traer / aumentar / modificar | Each names what it is: "uma estimativa", "o ritmo", "o CSS". ES: "subir" weighed. |
| Read (runs, swims) | "outdoor runs were read" `P/settings/whatTrainingShowsWords.tsx:299` | Analisadas / Analisados | Analizadas | **?** Of what the application read. "Lidas" / "leídas" was first read as by a person. After the days and before the count, so it agrees with no number. |

### Sports

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Bike (the sport) | "Bike" `P/planning/words.ts:73` | Bike | Bici | PT: "ciclismo" for the discipline; triathletes say "bike". |
| Ride (one session) | "Ride" `P/planning/words.ts:66` | Pedal | Bici | **?** PT: "pedalada" also used; plural "pedais". ES has no short everyday noun: "Bici" on a card, "salida en bici" in a sentence (indoors, "sesión en bici", which what the rides show in Settings says of every ride, since only the trainer measures power; of either, beside a run of the same day, "sesión de bici"). A race's ride has a row of its own. |
| Run (sport and session) | "Run" `P/planning/words.ts:67` | Corrida | Carrera | ES: "carrera" is also a race, so races are "prueba" or "competición" here, and "runs" are "sesiones de carrera"; PT: "treinos de corrida", since "uma semana com corridas" reads as a week with races. ES: where the run owns a number, "la carrera a pie". |
| Swim (sport and session) | "Swim" `P/planning/words.ts:68` | Natação | Natación | Plural: "treinos de natação" / "sesiones de natación". |
| Runs and swims (together) | "All runs and swims compared" `P/statistics/runsAndSwimsCheckWords.ts:32` | Treinos de corrida e de natação | Sesiones de carrera y de natación | PT: "corridas e treinos de natação" weighed: two genders. As the names of two groups: "Corridas", "Treinos de natação" (section 4) / "Sesiones de carrera", "Sesiones de natación". |
| Ride, Run (the head of a column of names) | "Ride" `P/statistics/ridesCheckWords.ts:37` | Pedal, Corrida | Sesión en bici, Sesión de carrera | ES: "Bici", "Carrera" weighed: a sport, or a race. |
| Cycling / Running / Swimming / Triathlon | "Cycling" `P/settings/goalWords.ts:20` | Ciclismo / Corrida / Natação / Triathlon | Ciclismo / Carrera / Natación / Triatlón | **?** PT: "triatlo" is the dictionary's form in Brazil; "triathlon" is what athletes and federation write. |
| Easy riding / running / swimming | "Easy riding that brings" `B/planner/model.py:63` | Pedal leve / corrida leve / natação leve | Pedaleo suave / carrera suave / natación suave | Follows Easy session. ES: "bici suave" was the draft's. |
| Easy spinning (between repeats) | "with easy spinning between" `B/words/catalogs/templates.yaml:122` | Pedal leve | Pedaleo suave | **?** PT: "giro leve" weighed. |
| On the trainer | "On the trainer" `P/PlannedSessionPage.tsx:99` | No rolo | En rodillo | The turbo trainer, never a person. PT: "no smart trainer" too. ES: "rodillo" is understood widely; some countries say "simulador". |
| Outdoors | "Outdoors" `P/PlannedSessionPage.tsx:100` | Ao ar livre | Al aire libre | PT: "na rua" is the spoken form. |
| Outdoor ride | "An outdoor ride has heart rate targets only." `B/words/catalogs/rules.yaml:210` | Pedal ao ar livre | Salida en bici al aire libre | Follows Ride and Outdoors. |
| Ride with power | "Ride with power" `P/statistics/heartRateCheckWords.ts:49` | Pedal com potência | Sesión en bici con potencia | "Pedal com medidor" / "sesión con medidor" weighed. |
| On the treadmill | "On the treadmill" `P/PlannedSessionPage.tsx:101` | Na esteira | En cinta | ES: "caminadora" (Mexico), "trotadora" (Chile). "Cinta" is the most widely understood. |
| In the pool | "In the pool" `P/PlannedSessionPage.tsx:102` | Na piscina | En piscina | ES: "alberca" (Mexico), "pileta" (Argentina); "piscina" is understood in both. |
| In open water | "In open water" `P/PlannedSessionPage.tsx:103` | Em águas abertas | En aguas abiertas |  |
| Laps (of the pool) | "refused the laps of" `P/settings/IntervalsSection.tsx:192` | Voltas | Vueltas | **?** A lap here is a recorded stretch, often of 400 m or 200 m, not one length of the pool. PT: "parciais" is an option. |
| The ride of a race | "The ride's range" `B/words/catalogs/race_day.yaml:8` | A bike | La bici | PT: a race's ride is "Bike", a session's is "Pedal". |
| The run of a race; what the run owns | "the run's threshold pace" `P/calendar/raceDayWords.ts:19` | A corrida | La carrera a pie | ES: "carrera" alone would read as the race there. The sport's name on a card stays "Carrera". |
| Virtual ride | "Virtual ride" `S/activityTypeWords.ts:12` | Pedal virtual | Bici virtual |  |
| Mountain bike ride | "Mountain bike ride" `S/activityTypeWords.ts:13` | Pedal de mountain bike | Bici de montaña | ES: it is also the name of the bicycle. |
| Gravel ride | "Gravel ride" `S/activityTypeWords.ts:14` | Pedal de gravel | Bici de gravel |  |
| Track ride | "Track ride" `S/activityTypeWords.ts:15` | Pedal em pista | Bici en pista |  |
| Cyclocross | "Cyclocross" `S/activityTypeWords.ts:16` | Ciclocross | Ciclocross | **?** ES: "ciclocrós", the adapted spelling, weighed. |
| Virtual run | "Virtual run" `S/activityTypeWords.ts:18` | Corrida virtual | Carrera virtual | **?** ES: could read as a virtual race. |
| Trail run | "Trail run" `S/activityTypeWords.ts:19` | Corrida em trilha | Carrera de trail | **?** PT: "trail run" weighed. ES: "carrera de montaña" says mountain. |
| Yoga | "Yoga" `S/activityTypeWords.ts:22` | Yoga | Yoga | PT: "ioga" is the dictionary's form. |
| Pilates | "Pilates" `S/activityTypeWords.ts:23` | Pilates | Pilates |  |
| Weight training | "Weight training" `S/activityTypeWords.ts:24` | Musculação | Musculación | **?** "Treino de força" / "Entrenamiento de fuerza" weighed. |
| Indoor (an activity) / indoors | "Indoor" `P/calendar/activityPageWords.ts:8` | Em ambiente fechado | En interior | **?** The same words in an edit made outside ("whether it is indoors"). PT: "indoor" is shorter and is said. ES: "bajo techo". |
| Any sport / swim only (of a window) | "any sport" `P/settings/windows.ts:21` | Qualquer esporte / só natação | Cualquier deporte / solo natación | "Somente" / "solamente" weighed. Settings and Planning's editor read the same words, since step 8. |
| Outdoor run | "No outdoor run" `B/words/catalogs/proposals.yaml:12` | Corrida ao ar livre | Sesión de carrera al aire libre | ES: "carrera al aire libre" reads as a race. |
| Pool swim | "No pool swim" `B/words/catalogs/proposals.yaml:32` | Treino de natação na piscina | Sesión de natación en piscina |  |
| The sports you practice | "The sports you practice" `P/settings/profileWords.ts:9` | Os esportes que você pratica | Los deportes que practicas |  |
| Amateur, recreational (athletes) | "amateur half distance triathletes" `B/words/catalogs/sources.yaml:35` | Amadores, recreativos | Aficionados, recreativos | Of the athletes of a study. |
| Age groupers | "age groupers' race power" `B/words/catalogs/sources.yaml:95` | Atletas de categorias por idade | Atletas de grupos de edad | **?** "Amadores" / "amateurs" weighed: it is not what the English says (section 4). |
| Triathlon (inside a sentence) | "A triathlon needs a format" `B/words/catalogs/goals.yaml:21` | Triathlon | Triatlón | With a small letter: "um triathlon", "un triatlón". The discipline's words; "triatlo" weighed in PT. |
| Ultra-endurance | "an ultra-endurance triathlon" `B/words/catalogs/sources.yaml:86` | Ultraendurance | Ultrarresistencia |  |
| A swim, as an event | "The distance of a swim" `B/words/catalogs/goals.yaml:41` | Prova de natação | Prueba de natación | **?** "Natação" / "natación" alone weighed: it is an event's distance. |
| Easy rides (the name of a figure) | "Easy rides" `P/settings/preferencesWords.ts:22` | Pedais leves | Sesiones suaves en bici | **?** PT: "Treinos leves de bike" weighed, since "pedais" is first the bike's pedals (section 4). ES: "Salidas suaves en bici" weighed: they may be on the trainer. |
| Does not name (a profile, a sport) | "Your profile does not name the bike." `P/settings/goalWords.ts:139` | Não inclui | No incluye | **?** "Não indica" / "no indica" weighed. Of two or three sports: "nem" / "ni" before the last. |

### Sessions and their steps

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Session (planned) | "Planned session" `P/PlannedSessionPage.tsx:75` | Treino | Sesión | PT: "sessão" is correct but nobody plans "uma sessão de corrida". ES: "entreno" (Spain) or "entrenamiento"; "sesión" is neutral. |
| Workout | "Other recordings of this workout" `P/ActivityPage.tsx:217` | Treino | Entrenamiento | PT uses one word for session and workout: no screen needs the two apart. |
| Activity (recorded) | "Activity" `P/ActivityPage.tsx:64` | Atividade | Actividad | What was done; never "treino" where the screen sets planned beside done. |
| Key session | "Key session" `P/calendar/PlannedCard.tsx:65` | Treino-chave (plural: treinos-chave) | Sesión clave (plural: sesiones clave) | PT: "treino de qualidade" is also said, but a long ride can be key too. |
| Key run / key ride | "This key run starts too soon after a key ride." `B/words/catalogs/rules.yaml:114` | Treino-chave de corrida / de bike | Sesión clave de carrera / de bici | ES: "sesión clave de carrera" can be read as a race session (section 4). Of the swim: "de natação" / "de natación". |
| Easy session | "only short easy sessions" `P/settings/EventForm.tsx:284` | Treino leve | Sesión suave | PT: "regenerativo" is easier still; do not use it here. |
| Benchmark ride | "Benchmark ride" `B/words/catalogs/benchmarks.yaml:4` | Pedal de referência | Sesión de referencia en bici | **?** The same easy ride every few weeks at the same watts. Never "teste" / "test", which is a threshold's. ES has no short noun for a ride; in a sentence that already names the bike, "sesión de referencia". |
| Series (of benchmark rides) | "No series is running" `B/words/catalogs/benchmarks.yaml:13` | Série de referência; "a série" once named | Serie de referencia; "la serie" once named | **?** The rides made on one FTP, not the repeats of a session: ES says "series" for Repeats and PT "séries" for Sets, so say "de referência" / "de referencia" at its first use. To start: "iniciar" / "empezar". To run: "estar em andamento" / "estar en curso". |
| Long ride | "Long ride" `P/planning/words.ts:127` | Pedal longo | Salida larga | PT: "longão de bike" in speech. ES: "salida larga en bici" in a sentence, where nothing else names the bike; "fondo" in much of Latin America. |
| Long run | "Long run" `P/planning/words.ts:128` | Corrida longa | Rodaje largo | **?** PT: "longão" is what runners say; the plain form picked to match "pedal longo". ES: "tirada larga" (Spain), "fondo" (Latin America); whether "rodaje largo" is understood in both is open (section 4), "carrera larga" could read as a long race. |
| Long swim | "Long swim" `P/planning/planWords.ts:175` | Natação longa | Natación larga | The server names only the bike's and the run's long sessions today. In a sentence, "o treino longo de natação" / "la sesión larga de natación": "a natação longa" / "la natación larga" is not what swimmers say. |
| Long session | "(long session)" `P/planning/planWords.ts:358` | Treino longo | Sesión larga | Of any sport, and after the name of a template that is its sport's long one. |
| The sport's long session | "The sport's long session" `P/settings/methodologyWords.tsx:64` | O treino longo deste esporte | La sesión larga de este deporte | **?** Under a template, after its sport. "Do esporte" / "del deporte" weighed. |
| Brick | "Bricks" `P/planning/briefLines.ts:63` | Brick | Brick | **?** Kept. PT: "treino de transição" is as common, longer, and leads to phrases like "transição da transição". ES: "transición" or "entrenamiento combinado". Masculine in both. |
| Transition run | "a transition run of 10 to 20 minutes" `B/words/catalogs/sources.yaml:110` | Corrida de transição | Carrera de transición | The short run after a ride, in a source's own words. The session is a Brick. |
| Bike, then run | "Bike, then run" `P/planning/words.ts:84` | Bike e depois corrida | Bici y luego carrera | The other three kinds follow it: "Natação, bike e depois corrida". |
| Brick day | "A brick goes only on a brick day of this week" `B/words/catalogs/brief.yaml:34` | Dia de brick | Día de brick |  |
| Back to back (a brick's legs) | "A brick's legs back to back in one window" `B/words/catalogs/rules.yaml:191` | Um logo depois do outro | Uno justo después del otro | "Em sequência" / "seguidos" weighed. |
| Race order (of a brick) | "in race order" `B/words/catalogs/rules.yaml:176` | Na ordem da prova | En el orden de la prueba | "Na ordem de prova" / "en el orden de competición" weighed. Open in PT (section 4). |
| Double threshold day | "Double threshold day" `P/planning/words.ts:105` | Dia de limiar duplo | Día de doble umbral | "Double threshold" is also said in English in both. The English "double days" is the same here, never "dias duplos". |
| Double session, double day (in a source) | "two double sessions and one harder session a week" `B/words/catalogs/sources.yaml:139` | Treino de limiar duplo, dia de limiar duplo | Sesión de doble umbral, día de doble umbral | The English of these notes says only "double" (section 4). Follows Double threshold day. |
| Single session (against a double day) | "so it holds single sessions instead" `B/words/catalogs/week.yaml:76` | Treino simples | Sesión simple | **?** "Treino único" / "sesión única" read as the only one, or one of its kind. ES: "sesión suelta" weighed. |
| Single threshold session | "Single threshold sessions" `B/words/catalogs/methodologies.yaml:34` | Treino simples de limiar | Sesión simple de umbral | **?** Follows Single session (section 4). |
| Race-specific session | "none of its race-specific sessions" `B/words/catalogs/week.yaml:89` | Treino específico de prova | Sesión específica de competición | Open in ES (section 4): the race is "prueba" elsewhere. |
| Key sessions for a distance | "Key sessions for the half distance." `P/planning/planWords.ts:201` | Treinos-chave para a meia distância. | Sesiones clave para la media distancia. | Also "a distância sprint", "a distância olímpica", "a distância completa" / "la distancia sprint", "la distancia olímpica", "la distancia completa". |
| For the … distance (a template) | "For the sprint distance" `P/settings/methodologyWords.tsx:267` | Para a distância sprint / a distância olímpica / a meia distância / a distância completa | Para la distancia sprint / la distancia olímpica / la media distancia / la distancia completa |  |
| A session by its day, title and start | "'s … at …" `P/planning/planWords.ts:380` | …, no sábado às 18:00 | …, el sábado a las 18:00 | **?** The title goes first, so that nothing agrees with it. PT: "… de sábado às 18:00" weighed. From 01:00 to 01:59: "à" / "a la". |
| Purpose (of a session) | "Purpose and steps" `S/layout/coach/draftWords.tsx:124` | Finalidade | Finalidad | "Propósito" weighed. |
| Steps | "Steps" `P/calendar/Steps.tsx:40` | Etapas | Pasos | PT: "passos" sounds like walking. A race's legs are "trechos", so the two stay apart. |
| Warm-up | "Warm-up" `P/calendar/Steps.tsx:54` | Aquecimento | Calentamiento | The heading sent to Intervals.icu too (`B/publishing/text.py`): not confirmed whether Intervals.icu reads that word as a keyword. |
| Work (a step) | "Work" `P/calendar/Steps.tsx:55` | Esforço | Trabajo | **?** PT: "tiro" or "estímulo" in speech; "trabalho" reads as a job. |
| Recovery (a step) | "Recovery" `P/calendar/Steps.tsx:56` | Recuperação | Recuperación |  |
| Easy minutes, easy seconds | "with two easy minutes between" `B/words/catalogs/templates.yaml:125` | Minutos leves, segundos leves | Minutos suaves, segundos suaves | Between repeats, or at the end. |
| Short easy rest | "with a short easy rest between" `B/words/catalogs/templates.yaml:180` | Descanso curto e leve | Descanso corto y suave | **?** Between the repeats of a swim. "Pausa curta" / "pausa corta" weighed (section 4). |
| Cool-down | "Cool-down" `P/calendar/Steps.tsx:57` | Desaquecimento | Enfriamiento | **?** PT: "volta à calma", "soltura" (swim). ES: "vuelta a la calma" is the usual term in Spain; "enfriamiento" is short and understood everywhere. Also sent to Intervals.icu. |
| Warm-up and cool-down lengths (of a swim) | "its warm-up and cool-down lengths lie in the ranges it gives" `B/words/catalogs/sources.yaml:26` | As distâncias do aquecimento e do desaquecimento | Las distancias del calentamiento y del enfriamiento | In metres there, so not Length of a session, which is time. |
| Intervals | "Short intervals" `B/methodology/files/polarized_80_20.yaml:172` | Intervalos | Intervalos | PT: "intervalado" for the whole session. ES: "series" in Spain. |
| Repeats | "One more repeat at each level" `B/methodology/files/polarized_80_20.yaml:201` | Tiros | Series | **?** PT: "repetições" is safer but not what is said; to some "tiro" suggests going all out, which a threshold repeat is not. ES: "repeticiones" in parts of Latin America. |
| Repeat lengths | "repeat lengths, rests, the top levels" `B/words/catalogs/sources.yaml:133` | Durações dos tiros | Duraciones de las series | In minutes there. |
| Repeat (one, a row's head) | "Repeat" `P/calendar/recordingWords.ts:113` | Tiro | Serie | The singular of Repeats: what changes there changes here. A row says "1 de 4". |
| Block (of repeats) | "Block 2, repeat 1 of 4" `P/calendar/recordingWords.ts:122` | Bloco 2, tiro 1 de 4 | Bloque 2, serie 1 de 4 | Only in a session with more than one block of repeats. |
| Level (of a session) | "Level 1" `P/planning/words.ts:157` | Nível | Nivel | Small letters inside a line: "nível 2". |
| At each level | "One more repeat at each level" `B/words/catalogs/templates.yaml:125` | A cada nível | En cada nivel |  |
| First level (of a template) | "above its template's first level" `B/words/catalogs/rules.yaml:70` | Primeiro nível | Primer nivel |  |
| Template | "moves to its next level" `B/adaptation/weekly.py:228` | Modelo de treino | Plantilla | ES: "plantilla de sesión" when alone. |
| Its template (of a session) | "shorter than its template allows" `B/words/catalogs/rules.yaml:218` | O modelo dele | Su plantilla | **?** PT: "seu modelo" would read as yours, and "o modelo de treino dele" would say "treino" twice in a sentence. Of the double threshold days it is "seu modelo de treino": there "o modelo dele" was read as unclear. |
| Its, their (of a template named before) | "swim_css_100s (its 10 repeats)" `B/words/catalogs/sources.yaml:41` | The article alone: "os 10 tiros" | Su, sus: "sus 10 series" | PT: "seus" would read as yours, and "dele" at each turn is heavy. |
| Fill template | "A session of a fill template lasts within" `B/words/catalogs/rules.yaml:224` | Um treino que completa a carga da semana; its template, o modelo dele | Una sesión que completa la carga de la semana; its template, su plantilla | "Modelo de preenchimento" / "plantilla de relleno" weighed. The words of a session's reason. Without "a carga" / "la carga" it reads as the week's last session. |
| The fills, a fill session | "the cool-downs and the fills" `B/words/catalogs/sources.yaml:20` | Os treinos que completam a carga | Las sesiones que completan la carga | Follows Fill template, without "da semana" / "de la semana". |
| Easy template | "longer than its easy template's shortest" `B/words/catalogs/rules.yaml:142` | Modelo de treino leve | Plantilla de sesión suave | Follows Easy session. |
| Length (of a session) | "Length" `P/PlannedSessionPage.tsx:175` | Duração | Duración | Always time here, never distance. |
| Race pace | "at half distance race pace" `B/methodology/files/long_distance.yaml:788` | Ritmo de prova | Ritmo de competición |  |
| Race effort | "at half distance race effort" `B/words/catalogs/templates.yaml:140` | Esforço de prova | Esfuerzo de competición | Follows Race pace. |
| Start (of a session) | "Start" `P/planning/editorWords.ts:31` | Início | Inicio | The name of a field. "Horário" / "Hora de inicio" weighed. As the start of an edit made outside. |
| Times (of planned sessions) | "their titles, times, lengths and loads" `B/words/catalogs/coach.yaml:166` | Horários | Horarios | The times of day. |
| Top level | "This is the top level" `B/words/catalogs/report.yaml:21` | Nível mais alto | Nivel más alto | "Último nível" / "último nivel" weighed. |
| Run (of sessions of one template) | "each session of its run" `B/words/catalogs/coach.yaml:178` | Sequência | Secuencia | Not the sport. |
| Becomes (an easy session) | "so it becomes an easy session" `B/words/catalogs/adapt.yaml:12` | Vira | Se convierte en | PT: "se torna" is formal. |
| Sets (in training) | "Sets in training" `B/words/catalogs/proposals.yaml:50` | As séries dos treinos | Las series de los entrenamientos | **?** PT: "tiros", the word of Repeats, weighed: a set is of several. Of a set of a swim in a source too: ES says "serie" of the set and of its repeats, side by side; "bloque" weighed. |
| After (a set: modelled on it) | "after a set of 6 x 400 m" `B/words/catalogs/sources.yaml:113` | Com base em | A partir de | "Depois de" / "después de" would say later in time. |
| Fuel (the part's heading) | "Fuel" `P/calendar/fuelWords.ts` | Alimentação no treino | Alimentación en el entrenamiento | **?** "Combustível" / "combustible" reads as petrol. During the session only, never the day's meals. |
| Carbohydrate | "g of carbohydrate an hour" `P/calendar/fuelWords.ts` | Carboidrato | Carbohidrato | The plural in a sentence, "carboidratos" / "carbohidratos", as the page has it. |
| Carbohydrate taken | "The carbohydrate taken is" `B/words/catalogs/check_in.yaml:12` | Carboidratos consumidos | Carbohidratos tomados | **?** Of a workout done, in grams over the whole of it. In the plural, as in a sentence. |
| Gut | "How your gut felt" `B/words/catalogs/check_in.yaml:15` | Intestino | Intestino | **?** How it felt during the workout. "Estômago" / "estómago" names only a part of it. |
| To log (what was taken) | "log what you took" `B/words/catalogs/check_in.yaml:18` | Registrar | Registrar | **?** The athlete writes it down. "Registro" alone is a recording. |
| Grams an hour | "60 g an hour" `P/calendar/fuelWords.ts` | g por hora | g por hora | The unit stays "g", as km and min do. |
| Mouth rinse | "a mouth rinse" `P/calendar/fuelWords.ts` | Bochecho | Enjuague bucal | **?** A carbohydrate drink held in the mouth and spat out. ES: "enjuague bucal" is also the product sold for the teeth. |
| Glucose and fructose mix | "a mix of glucose and fructose" `P/calendar/fuelWords.ts` | Mistura de glicose e frutose | Mezcla de glucosa y fructosa |  |
| Take with practice (an intake) | "With practice in training, some athletes take up to" `P/calendar/fuelWords.ts` | Com prática nos treinos, consumir | Con práctica en los entrenamientos, tomar | **?** What some athletes do, never an instruction. "Such a mix" is the one of the sentence before: "uma mistura assim" / "una mezcla así". |
| Studies have not shown (a gain) | "Studies so far have not shown that it makes you faster" `P/calendar/fuelWords.ts` | Os estudos não mostraram que isso faça você ir mais rápido | Los estudios no han mostrado que eso te haga ir más rápido | **?** Not shown, which is less than shown to be false. "So far" is "Até agora" / "Hasta ahora". "Mais rápido" / "más rápido" goes with the verb, so it agrees with nobody. |

### Marks and verdicts on a session

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Planned | "Planned" `P/calendar/PlannedCard.tsx:61` | Planejado / Planejada | Planificado / Planificada | Before a sport on the card: "Pedal planejado", "Corrida planejada". The sport moves in front. |
| Done | "Done" `P/calendar/match.ts:15` | Feito | Hecha | Agrees with "treino" (m) in PT and "sesión" (f) in ES. As a heading beside Planned: "Feito" / "Hecho". |
| Planned / Done (a workout attached to a message) | "Planned" `S/layout/coach/panelWords.ts:93` | Planejado / Feito | Planificado / Hecho | Agrees with "treino" and "entrenamiento", both masculine. |
| Done as planned | "Done as planned" `P/calendar/match.ts:11` | Feito como planejado | Hecha según lo planificado |  |
| As done (training, in a study) | "the training of Ironman triathletes as done" `B/words/catalogs/sources.yaml:74` | Como foi feito | Tal como se hizo |  |
| Partial | "Partial" `P/calendar/match.ts:12` | Parcial | Parcial |  |
| Exceeded | "Exceeded" `P/calendar/match.ts:13` | Acima do planejado | Por encima de lo planificado | "Excedido" sounds like a fault in both. |
| Missed | "Missed" `P/calendar/match.ts:19` | Não feito | No hecha | The day passed and nothing was done. PT: "perdido" also used. Must stay apart from Skipped. |
| Unplanned | "Unplanned" `P/calendar/match.ts:22` | Fora do plano | Fuera del plan | Said of an activity; the phrase avoids agreement. |
| Nothing planned it (an activity) | "that nothing planned it" `B/words/catalogs/coach.yaml:175` | Está fora do plano | Está fuera del plan | Follows Unplanned. |
| Skipped | "Skipped" `P/planning/words.ts:172` | Pulado | Omitida | The athlete chose it. ES: "saltada" is closer to speech. |
| Locked | "Locked" `P/planning/words.ts:171` | Travado | Bloqueada | PT: "bloqueado" reads as something forbidden to you. |
| Changed by hand | "Changed by hand" `P/planning/words.ts:170` | Alterado à mão | Modificada a mano | Short on the month's card: "À mão" / "A mano". |
| Edited outside | "Edited outside" `P/planning/words.ts:174` | Editado fora | Editada fuera | Outside the app, in Intervals.icu. |
| Written by the coach | "Written by the coach" `P/planning/words.ts:175` | Escrito pelo treinador | Escrita por el entrenador | Short: "Do treinador" / "Del entrenador". |
| Breaks a rule | "Breaks a rule" `P/planning/words.ts:173` | Quebra uma regra | Incumple una regla |  |
| Below / Within / Above its target | "Below its target." `P/planning/reportWords.ts:18` | Abaixo do alvo / No alvo / Acima do alvo | Por debajo del objetivo / Dentro del objetivo / Por encima del objetivo |  |
| Done as planned, short | "Done as planned" `P/calendar/matchingWords.ts:12` | Como planejado | Según el plan | Only in the month's narrow cell, where English keeps the long one. |
| Exceeded, short | "Exceeded" `P/calendar/matchingWords.ts:14` | Acima do plano | Supera el plan | **?** Only in the month's narrow cell. ES: "por encima" does not say of what. |
| Breaks a rule, short | "Breaks a rule" `P/planning/sessionWords.ts:73` | Quebra regra | Incumple regla | Only in the month's narrow cell. |
| Broken rule | "A broken rule is a warning" `P/planning/violationWords.ts:14` | Regra quebrada | Regla incumplida | Of a week: "Regras que esta semana quebra" / "Reglas que incumple esta semana". Follows Breaks a rule. |
| New (of a broken rule) | "New" `P/planning/violationWords.ts:23` | Nova | Nueva | Agrees with "regra" / "regla". Another thing said to be new has its own entry. |
| None. (of broken rules) | "None." `P/planning/violationWords.ts:21` | Nenhuma. | Ninguna. | Agrees with "regra" / "regla". Of sessions it is an entry of its own: "Nenhum." / "Ninguna.". |
| None (a pace; a load) | "None" `P/statistics/gradeAdjustedPaceCheckWords.ts:46` | Nenhum; Nenhuma | Ninguno; Ninguna | In a table, in place of what a run does not carry. Agrees with "ritmo" and with "carga". "Sem valor" / "Sin valor" weighed. |
| None (a pace difference; whether it agrees) | "None" `P/statistics/gradeAdjustedPaceCheckWords.ts:48` | Sem valor; Sem resultado | Sin valor; Sin resultado | "Nenhuma" / "ninguna" of a difference would say that the two are equal. |
| Work in range | "Work in range" `P/calendar/matchedWords.tsx:35` | Esforço dentro da faixa | Trabajo dentro del rango |  |
| Not done or not read | "Not done or not read" `P/calendar/matchedWords.tsx:45` | Não feito ou não lido | No hecho o no leído |  |
| Not measured | "Not measured." `P/calendar/matchedWords.tsx:47` | Não medido | No medido |  |
| Not checked | "Not checked." `P/calendar/matchedWords.tsx:49` | Não verificado | No comprobado |  |
| Met / Not met (a data check) | "Met" `P/statistics/checksWords.ts:29` | Cumpre / Não cumpre | Cumple / No cumple | **?** Whether enough agrees. "Atendido" / "cumplido" weighed (section 4). |
| Held (a ceiling) | "Held." `P/calendar/matchedWords.tsx:50` | Respeitado | Respetado | **?** Agrees with "teto" / "techo". "Mantido" / "Mantenido" weighed. |
| Over (a ceiling) | "Over." `P/calendar/matchedWords.tsx:51` | Ultrapassado | Superado | **?** PT: it also means out of date. "Acima" / "Por encima" would repeat in the next line. |
| Held (what a repeat held against its target) | "Held" `P/calendar/recordingWords.ts:114` | Média | Media | The head of a column: the mean of the whole repeat. "Mantido" / "Mantenido" weighed: alone as a column's head it read as a status. Apart from Held of a ceiling, "Respeitado" / "Respetado". |
| Heart rate since the first (repeat) | "Heart rate since the first" `P/calendar/recordingWords.ts:115` | FC desde o 1º tiro | FC desde la 1.ª serie | The rise in a sentence: "a subida da FC" / "la subida de la FC". "Subida" alone is a climb of the road, the row Climb. |
| Heart rate at the end (of a repeat) | "Heart rate at the end" `P/calendar/recordingWords.ts:116` | FC no fim | FC al final |  |
| Read by (a pace) | "Read by the pace as recorded." `B/words/catalogs/sessions.yaml:55` | Leitura pelo ritmo | Lectura por el ritmo | A noun, to avoid agreement. |
| Already trained | "This session was already trained" `B/words/catalogs/adapt.yaml:29` | Já foi feito | Ya se hizo | **?** The opposite of "não foi feito" / "no se hizo", in the same words. "Já foi treinado" / "ya se entrenó" weighed: neither is said of a session. |
| Added / Deleted (a session's mark) | "Added" `P/planning/previewWords.ts:99` | Adicionado / Excluído | Añadida / Eliminada | On the coach's card of changes. The kinds of change in the history say the same words, from entries of their own. |
| Of … planned (beside what was done) | "planned" `P/planning/reportBlockWords.tsx:245` | De … no plano | De … en el plan | **?** "De 1 h planejada" agrees with nothing certain. As the page of a planned session says it. |
| Carried out (a session, by an activity) | "the activity that carried it out" `B/words/catalogs/coach.yaml:169` | A atividade com que o treino foi feito | La actividad con la que se hizo la sesión |  |
| Done against it (a session) | "what was done against it" `B/words/catalogs/coach.yaml:169` | Feito em relação a ele | Hecho respecto a ella |  |
| Time not recorded / no load | "time not recorded" `P/planning/reportBlockWords.tsx:248` | Tempo não registrado / sem carga | Tiempo no registrado / sin carga | Inside a line, in small letters. |
| Not planned (activities) | "Not planned" `P/planning/reportBlockWords.tsx:34` | Não planejadas | No planificadas | **?** A heading of the report, over activities. "Fora do plano" / "Fuera del plan" is Unplanned's. |
| Effort (how hard a workout was) | "Effort" `P/calendar/checkInWords.ts:7` | Esforço | Esfuerzo | From 1 to 10: "Esforço 7 de 10" / "Esfuerzo 7 de 10". Portuguese has the same word in Work in range and Best effort, where it is another thing. |
| Very easy, Moderate, Hard, Very hard, Maximal (words of the effort) | "Very easy" `P/calendar/checkInWords.ts:68` | Muito fácil, Moderado, Difícil, Muito difícil, Máximo | Muy fácil, Moderado, Duro, Muy duro, Máximo | They agree with "esforço" / "esfuerzo". |
| Rated (an effort) | "Rated 9 or 10 for effort" `B/words/catalogs/check_in.yaml:21` | Avaliado (o esforço); avaliar | Valorado (el esfuerzo); valorar | Agrees with "esforço" / "esfuerzo". PT: the word of Judged and Not judged yet too, which are said of a week or a session. |
| How it felt | "How it felt" `P/calendar/checkInWords.ts:8` | Como você se sentiu | Cómo te sentiste | Of the athlete, where the English speaks of the workout. |
| Strong, Good, Normal, Poor, Weak (how it felt) | "Strong" `P/calendar/checkInWords.ts:97` | Forte, Bem, Normal, Mal, Sem força | Fuerte, Bien, Normal, Mal, Débil | From rule 2: no word agrees with the athlete, so "Sem força" and not "Fraco". In a line, in small letters: "Você se sentiu bem" / "Te sentiste bien". |
| Why? (the reasons) | "Why?" `P/calendar/checkInWords.ts:9` | Por quê? | ¿Por qué? | Before the reasons given: "Por quê: …" / "Por qué: …". |
| Too hard, Tired, Slept badly | "Too hard" `P/calendar/checkInWords.ts:147` | Difícil demais, Cansaço, Dormi mal | Demasiado duro, Cansancio, Dormí mal | Reasons. The noun in place of "cansado", from rule 2. |
| Ill, Short of food, Heat | "Ill" `P/calendar/checkInWords.ts:150` | Doente, Pouca comida, Calor | Enfermedad, Poca comida, Calor | Reasons. |
| No time, Pain or injury, Equipment | "No time" `P/calendar/checkInWords.ts:153` | Sem tempo, Dor ou lesão, Equipamento | Sin tiempo, Dolor o lesión, Equipo | Reasons. ES: "equipo" is also a team. |
| Conditions (of a workout) | "Conditions" `P/calendar/conditionsWords.ts:14` | Condições | Condiciones | The heading of the part: its temperature, its altitude and the two marks. |
| Hot (a workout's mark) | "Mark as hot" `P/calendar/conditionsWords.ts:30` | Treino no calor; a marca de calor | Entrenamiento con calor; la marca de calor | **?** Named by the workout, not by an adjective. "Quente" / "caluroso" weighed: said of a session they sound odd. The noun is Heat's, among the reasons. |
| At altitude (a workout's mark) | "Mark as at altitude" `P/calendar/conditionsWords.ts:32` | Treino em altitude; a marca de altitude | Entrenamiento en altitud; la marca de altitud | As Hot. |
| Marked hot, marked at altitude (counted) | "marked hot, … at altitude" `P/statistics/weeksWords.ts:34` | Marcados como treino no calor, … como treino em altitude | Marcados como entrenamiento con calor, … como entrenamiento en altitud | Of a week's sessions. Always with the noun, as Hot and At altitude: never "como no calor" / "como con calor". |
| Kept with this workout | "Kept with this workout. It changes nothing in your plan." `B/words/catalogs/check_in.yaml:16` | Guardado com este treino. | Guardado con este entrenamiento. | What an answer changes, said under it. |
| Does not count towards the next level | "Rated 9 or 10 for effort, so this session does not count towards the next level." `B/words/catalogs/check_in.yaml:21` | Esforço avaliado em 9 ou 10, por isso este treino não conta para o próximo nível. | Esfuerzo valorado en 9 o 10, por eso esta sesión no cuenta para el próximo nivel. | Said in the place of Kept with this workout, when the effort holds a level. |
| Set aside (a recording) | "This recording is set aside." `B/words/catalogs/check_in.yaml:5` | Foi deixado de lado | Se dejó de lado | As a state, of "registro". See Set aside, under Goals and events. |

### The week and the plan

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| The outline | "The outline" `P/planning/OutlineSection.tsx:29` | A estrutura do plano | La estructura del plan | **?** "Esboço" / "esquema" suggest a draft; the outline is final. |
| The week's brief | "This week’s brief" `P/planning/BriefPart.tsx:91` | As orientações desta semana | Las indicaciones de esta semana | **?** What the athlete or the coach asks of a week before it is made. PT: "briefing" is understood but suggests a meeting or a race briefing. |
| Split | "Split" `P/planning/briefLines.ts:55` | Divisão por esporte | Reparto por deporte | Alone, "divisão" / "reparto" says too little. |
| Your own split | "Planned with your own split" `P/planning/weekWords.ts:45` | Sua própria divisão por esporte | Tu propio reparto por deporte |  |
| Share (of a sport in the split) | "Each share in steps of" `P/planning/briefWords.tsx:43` | Percentual (plural: percentuais) | Porcentaje (plural: porcentajes) | **?** The same word on the form and in the server's refusals. "Partes" is vaguer, and "proporção" / "proporción" is kept for the time in each zone. |
| Steps (of the split, of a length) | "A sport's share is not on the split's steps" `B/words/catalogs/brief.yaml:23` | Passo; "vai em passos fixos" | Paso; "va en pasos fijos" | **?** PT: "segue incrementos" was not understood without guessing. A session's steps are "etapas" in PT and "pasos" in ES. |
| Sports by day | "Sports by day" `P/planning/briefLineWords.ts:16` | Esportes por dia | Deportes por día | A part of the brief. |
| Fill in (the brief) | "Fill in this week’s brief" `P/planning/briefWords.tsx:16` | Preencher | Completar | ES: "rellenar" is said more in Spain. |
| Ask the coach to draft it | "Ask the coach to draft it" `P/planning/briefWords.tsx:17` | Pedir um rascunho ao treinador | Pedir un borrador al entrenador | **?** A draft is "rascunho" / "borrador". PT: "Pedir ao treinador que faça um rascunho" is longer. |
| Draft, drafts (the coach) | "Drafting the week's brief" `B/words/catalogs/coach.yaml:138` | Rascunho; faz um rascunho de | Borrador; hace un borrador de | The verb is a phrase in both. |
| Not set (the parts of a brief) | "Not set:" `S/layout/coach/draftWords.tsx:111` | Sem definir | Sin definir | The parts follow it, with no gender to agree with. |
| Why (the reason of a brief) | "Why" `P/planning/weekWords.ts:65` | Motivo | Motivo | **?** The name of a line; the field says "Motivo (opcional)". "Por quê" / "Por qué" weighed. |
| The reason given | "The reason given is too long" `B/words/catalogs/brief.yaml:10` | O motivo informado | El motivo indicado |  |
| Progression | "The progression" `P/planning/words.ts:54` | Progressão | Progresión |  |
| The most your availability holds | "the most your availability holds" `P/planning/planWords.ts:98` | Máximo que cabe na sua disponibilidade | Máximo que cabe en tu disponibilidad | **?** What set a target load. PT: "que sua disponibilidade comporta" weighed. |
| Weekly hours | "The easy riding stops at the weekly hours." `B/planner/week.py:176` | Horas semanais | Horas semanales |  |
| Availability | "Availability" `P/settings/sections.ts:13` | Disponibilidade | Disponibilidad |  |
| Window (of time) | "windows of time on each day" `P/settings/AvailabilitySection.tsx:44` | Janela | Franja | **?** PT: "janela de treino" at its first use on a screen, "horário" is plainer. ES: "franja horaria" at first; "ventana" also understood. |
| Hours you can train | "each planned day's hours you can train" `B/words/catalogs/coach.yaml:187` | Os horários em que você pode treinar | Los horarios en los que puedes entrenar | The same windows, said plainly. |
| Availability windows | "fits in your availability windows" `B/words/catalogs/week.yaml:12` | Janelas de disponibilidade | Franjas de disponibilidad |  |
| Weekly template (of availability) | "No window of the weekly template" `B/words/catalogs/generate.yaml:21` | Modelo semanal | Plantilla semanal | "Semana-modelo" / "semana tipo" weighed. |
| Room (in a day, in a week) | "the week had no room for it" `B/words/catalogs/week.yaml:68` | Espaço | Espacio |  |
| Left out (of a week) | "This brick was left out" `B/words/catalogs/week.yaml:68` | Ficou de fora | Quedó fuera | "Foi deixado de fora" / "se dejó fuera" weighed. |
| Hold (what a week does not hold) | "that it does not hold" `B/words/catalogs/coach.yaml:193` | Ter | Tener | "A semana não tem" / "la semana no tiene". |
| The week this makes | "The week this makes" `S/layout/coach/draftWords.tsx:116` | A semana resultante | La semana resultante | **?** On the coach's card. "Como a semana fica" weighed. |
| Takes away | "Takes away:" `S/layout/coach/draftWords.tsx:113` | Treinos que saem da semana | Sesiones que salen de la semana | "Treinos removidos" weighed. |
| Days planned | "Days planned" `P/planning/outlineWords.ts:29` | Dias planejados | Días planificados |  |
| Rest day | "Rest day" `P/settings/PreferencesSection.tsx:554` | Dia de descanso | Día de descanso | PT: "day off" in speech. |
| Hard day | "At most two hard days in a row." `B/methodology/primitives.py:309` | Dia forte | Día fuerte | PT: "dia intenso" too. ES: "día duro" in Spain; "fuerte" is understood in both. |
| Heavy day; a harder session | "three heavy days a week" `B/words/catalogs/sources.yaml:136` | Dia pesado; um treino mais forte | Día pesado; una sesión más fuerte | **?** "Dia forte" / "día fuerte" weighed for the first: it is Hard day, and the English keeps two words (section 4). |
| Lighter day | "3 lighter days" `P/planning/words.ts:365` | Dia mais leve | Día más suave |  |
| Methodology | "Methodology" `P/settings/sections.ts:15` | Metodologia | Metodología | "Método" fits where space is short. |
| Choose a methodology; chosen | "Choose a methodology" `P/settings/methodologyWords.tsx:41` | Escolher uma metodologia; escolhida | Elegir una metodología; elegida |  |
| Change the methodology (for another) | "Change the methodology" `P/settings/methodologyWords.tsx:40` | Mudar de metodologia | Cambiar de metodología | **?** "Alterar a metodologia" / "modificar la metodología" weighed: they read as editing the methodology itself. |
| Methodologies installed; no longer installed | "Methodologies installed" `P/settings/methodologyWords.tsx:45` | Metodologias instaladas; não está mais instalada | Metodologías instaladas; ya no está instalada | Feminine. Of a file, see No longer installed. |
| What a methodology holds | "What … holds" `P/settings/methodologyWords.tsx:48` | O que contém | Qué contiene | **?** After the name and a colon, "Piramidal: o que contém", so that no article joins the name. "O que a metodologia … contém" weighed. |
| Meant for (a methodology) | "Meant for a half or a full distance triathlon." `B/words/catalogs/methodologies.yaml:43` | Pensada para | Pensada para | **?** "Indicada para" weighed. |
| Coach notes (of a methodology) | "the coach notes of the methodology you chose" `B/words/catalogs/coach.yaml:160` | As notas que a metodologia traz para o treinador | Las notas que la metodología trae para el entrenador | "Notas do treinador" would be notes the coach wrote. |
| Sources / Backs: | "Backs:" `P/settings/MethodologySection.tsx:509` | Fontes / Sustenta: | Fuentes / Respalda: | **?** PT: "Embasa:" weighed (section 4). |
| Behind (a field) | "at around 90% of maximum heart rate, behind hr_ceiling" `B/words/catalogs/sources.yaml:148` | Base de; before a verb, base para | Base de; before a verb, base para | **?** The source is the ground for it. "Em que se baseia" / "en los que se basa", the words of Behind it, must agree and do not fit a list of notes (section 4). |
| Beside (a field) | "beside intensity_distribution" `B/words/catalogs/sources.yaml:83` | Ao lado de | Junto a | "Comparado com" says more. |
| Against (a field) | "against swim_full_race_pace" `B/words/catalogs/sources.yaml:104` | Em comparação com | En comparación con | **?** "Em contraste com" / "en contraste con" weighed: the English may mean that the source speaks against the number. |
| The direction of (a phase's shares) | "the direction of phases.base.intensity_distribution" `B/words/catalogs/sources.yaml:50` | A direção de | La dirección de | **?** "O sentido em que mudam" / "el sentido en que cambian" weighed: clearer, and more than the English says (section 4). |
| It gives, its (of the source) | "the ranges it gives" `B/words/catalogs/sources.yaml:26` | Que a fonte indica, da fonte | Que indica la fuente, de la fuente | The source is named: the pronoun alone reads as the template's. |
| Made from | "Made from" `P/planning/MadeFromSection.tsx:86` | Feito a partir de | Hecho a partir de |  |
| Builds (a week) | "the week the engine builds from them" `B/words/catalogs/coach.yaml:193` | Monta | Crea |  |
| Also read (events a plan took into account) | "Also read:" `P/planning/outlineWords.ts:18` | O plano também leva em conta: … | El plan también tiene en cuenta: … | **?** "Também lidas" / "También leídas" is nearer the English and says little. |
| The weekly rules | "The weekly rules" `P/planning/madeFromWords.ts:32` | As regras semanais | Las reglas semanales | The rules that read a finished week and change the next. |
| In the way (of a week) | "In the way:" `B/words/catalogs/rules.yaml:8` | O que impede: | Lo que lo impide: | Before the rules no week could keep. PT: "No caminho:" was read as "on the way", and "Regras que impedem:" is wrong with one rule. ES: "Lo impide:" is singular before a list. Open in both (section 4). |
| Hold, pass (of a rule) | "Cross-sport rules hold" `B/words/catalogs/rules.yaml:123` | Respeitadas; uma semana respeita as regras | Respetadas; una semana respeta las reglas | "Cumprir" / "cumplir" weighed. |
| Cross-sport rules | "Cross-sport rules hold" `B/words/catalogs/rules.yaml:123` | Regras entre esportes | Reglas entre deportes |  |
| A rule stated as a fact | "the days before the event hold no key session" `B/words/catalogs/rules.yaml:136` | Não podem ter; só pode ter; precisa ser | No pueden tener; solo puede tener; debe hacerse | **?** Said as what may be. Word for word ("não têm", "no tienen") it reads as a contradiction beside a week that has one. A check, which names the rule as met, keeps the present: "não têm" / "no tienen". |
| Too soon after | "starts too soon after the key session before it" `B/words/catalogs/rules.yaml:56` | Cedo demais depois de | Demasiado pronto después de | **?** PT: "cedo demais após" weighed. |
| In a row (days) | "Too many hard days in a row" `B/words/catalogs/rules.yaml:84` | Seguidos | Seguidos | "Consecutivos" weighed. |
| At most the maximum, within bounds | "Consecutive hard days at most the maximum" `B/words/catalogs/rules.yaml:90` | Dentro do máximo; dentro dos limites | Dentro del máximo; dentro de los límites | **?** "No máximo o permitido" / "como mucho el máximo" weighed. |
| Shares its day (of a session) | "shares its day with another key session" `B/words/catalogs/rules.yaml:67` | Divide o dia com | Comparte el día con | PT: "compartilha" weighed. |
| Overlap | "This session overlaps a session before it." `B/words/catalogs/rules.yaml:165` | Se sobrepõe a; sobreposição | Se superpone a; superposición | **?** ES: "se solapa con" and "solapamiento" are said more in Spain. Of two windows: "duas janelas se sobrepõem" / "dos franjas se superponen". |
| Overlap in time (two sessions) | "Two sessions overlap in time" `B/words/catalogs/coach.yaml:97` | Se sobrepõem no horário | Se superponen en el horario |  |
| Stays on record | "The week planned now stays on record" `P/planning/replaceWords.ts:9` | Continua registrada | Sigue registrada | Of a week: feminine. |
| Warning (a mark, and before a sentence) | "the week is marked with a warning" `P/planning/briefWords.tsx:29` | Aviso | Aviso | ES: "advertencia" weighed. |
| Weekly report | "Weekly report" `P/planning/ReportBlock.tsx:71` | Relatório semanal | Informe semanal | ES: "reporte" in Latin America; "informe" is understood everywhere. |
| Weekly adaptation report | "a weekly adaptation report" `B/words/catalogs/coach.yaml:178` | Relatório semanal de adaptação | Informe semanal de adaptación |  |
| Made up (a missed key session) | "is marked skipped and made up on" `B/adaptation/inweek.py:79` | Reposto | Recuperada | PT: "repor um treino". ES: "recuperar una sesión" is natural but close to Recovery; the sentence must say "recuperar la sesión". |
| Dropped (a missed key session) | "so this one is dropped" `B/words/catalogs/adapt.yaml:53` | Descartado | Se descarta | Not made up on another day. "Não é reposto" weighed: it does not say that nothing more comes of it. |
| The rest of the week | "the rest of the week is made again" `B/words/catalogs/adapt.yaml:6` | O resto da semana | El resto de la semana | As the button Adapt the rest of this week. |
| What you keep | "around what you keep" `B/words/catalogs/adapt.yaml:6` | O que você mantém | Lo que conservas | **?** "Em torno do que você mantém" / "en torno a lo que conservas"; "a partir de" weighed. Follows Keep it. |
| Free day | "on a free day" `B/words/catalogs/adapt.yaml:15` | Dia livre | Día libre |  |
| Judged (a week's load) | "is not judged" `B/words/catalogs/report.yaml:13` | Avaliada | Se evalúa | Follows Not judged yet. In a verdict: "Não avaliada: …" / "Sin evaluar: …". |
| Written (a report); Write it now | "Write it now" `P/planning/reportBlockWords.tsx:28` | Escrito em …; Escrever o relatório agora | Escrito el …; Escribir el informe ahora | The button names the report: "Escrever agora" / "Escribir ahora" was read as if the athlete were to write. Again: "de novo" / "de nuevo". |
| Planned and done | "Planned and done" `P/planning/reportBlockWords.tsx:32` | Planejado e feito | Planificado y hecho | A heading of the report. |
| Sums (of a week) | "the week's sums" `B/words/catalogs/coach.yaml:166` | Totais | Totales |  |
| Changes for next week | "Changes for next week" `P/planning/reportBlockWords.tsx:35` | Alterações para a próxima semana | Cambios para la próxima semana | PT: "mudanças" weighed. |
| Made with your brief / the coach's brief | "Made with your brief" `P/planning/historyWords.ts:166` | Feita com suas orientações / com as orientações do treinador | Hecha con tus indicaciones / con las indicaciones del entrenador | Of a week: feminine. "A partir de" is Made from's. |
| No longer installed | "that is no longer installed" `B/words/catalogs/editor.yaml:86` | Não está mais instalado | Ya no está instalado | Of a methodology's file. |
| What was found (in a week) | "What was found" `P/planning/adaptWords.ts:13` | O que foi encontrado | Lo que se encontró | The heading. "Something else was found": "Algo mais foi encontrado" / "Se encontró algo más". |
| The usual week | "the usual week" `P/settings/singleDaysWords.tsx:17` | A semana habitual | La semana habitual | "Semana normal" weighed. Follows "faixa habitual" / "rango habitual". |
| Days that differ; differ (a day) | "Days that differ" `P/settings/singleDaysWords.tsx:14` | Dias diferentes da semana habitual; difere | Días distintos de la semana habitual; difiere | **?** The heading, and the name of that list wherever it is said. "Dias que diferem" / "Días que difieren" was the first choice (section 4). |
| A single day | "A single day can have" `P/settings/singleDaysWords.tsx:16` | Um dia específico | Un día concreto | **?** "Um único dia" / "un solo día" reads as one day at most (section 4). |
| Follows (a day, the usual week) | "follows the usual week again" `P/settings/singleDaysWords.tsx:31` | Segue | Sigue | Again: "volta a seguir" / "vuelve a seguir". |
| Not available (a day) | "Not available" `P/settings/singleDaysWords.tsx:19` | Sem disponibilidade | Sin disponibilidad | **?** "Não disponível" / "No disponible" weighed (section 4). In a sentence: "um dia em que você não tem disponibilidade" / "un día en el que no tienes disponibilidad". |
| Set (a single day) | "A day can be set" `B/words/catalogs/availability.yaml:11` | Definir | Definir | "Configurar" weighed. The verb of a threshold and of a goal too. |
| Names (a window, its sports) | "A window that names sports" `B/words/catalogs/availability.yaml:25` | Indica | Indica | **?** "Inclui" / "incluye" weighed, the brief's word for a day. |
| No preference | "No preference" `P/settings/preferencesWords.ts:24` | Sem preferência | Sin preferencia |  |
| A wish (the rest day) | "The rest day is a wish" `P/settings/preferencesWords.ts:26` | Um desejo | Un deseo | **?** "Um pedido" / "una petición" weighed. |
| Keeps (a day wished for) | "the plan keeps it when the week allows" `P/settings/preferencesWords.ts:26` | Respeita | Respeta | "Mantém" / "mantiene" weighed. As Hold of a rule. |
| Every second week | "every second week" `P/settings/preferencesWords.ts:39` | Em semanas alternadas | En semanas alternas | **?** "Semana sim, semana não" / "una semana sí y otra no" weighed. |
| Default shares (of the split) | "by its default shares" `P/settings/preferencesWords.ts:49` | Percentuais padrão | Porcentajes predeterminados | **?** ES: "por defecto" weighed. Follows Share (of a sport in the split). |

### Phases and kinds of week

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Phase | "Phase" `P/planning/OutlineSection.tsx:85` | Fase | Fase |  |
| In base / build / peak / taper | "Shares of the week in base" `P/settings/methodologyWords.tsx:223` | Na fase de base / construção / pico / polimento | En la fase de base / construcción / pico / afinamiento | **?** "Na base", "na construção" weighed. |
| Race-specific week | "eight race-specific weeks" `B/words/catalogs/methodologies.yaml:37` | Semana específica de prova | Semana específica de competición | Follows Race-specific session. |
| Kind (of a week) | "Kind" `P/planning/weekWords.ts:16` | Tipo | Tipo | "Tipo de semana" says more and is longer. |
| Build (phase) | "Build" `P/planning/words.ts:41` | Construção | Construcción | **?** PT: "build" or "específico". ES: "desarrollo", "específico". The literal word is what training apps show. |
| Peak (phase) | "Peak" `P/planning/words.ts:42` | Pico | Pico |  |
| Taper | "Taper" `P/planning/words.ts:43` | Polimento | Afinamiento | **?** PT: "polimento" is the coach's word, "taper" is also said. ES: "puesta a punto" (Spain) and "taper" / "tapering" are both real; "afinamiento" is short and used on both sides, but less so in speech. |
| Build week | "The next build week aims" `B/adaptation/weekly.py:162` | Semana de construção | Semana de construcción | ES: "semana de carga" is used and clashes with Load. |
| Recovery week | "A recovery week at least every four weeks." `B/methodology/primitives.py:379` | Semana de recuperação | Semana de recuperación | PT: "semana regenerativa". ES: "semana de descarga". |
| Focus block | "Focus block: …" `P/settings/goalWords.ts:101` | Bloco de foco | Bloque de enfoque | **?** Six to eight weeks that lean to one sport before a test. "Bloco específico" / "bloque específico" would clash with race-specific weeks. |
| Base, focus on the bike | "Base, focus on the bike" `P/planning/words.ts:416` | Base, com foco na bike | Base, con enfoque en la bici | "No pedal", "na corrida", "na natação": the article joins the preposition, so each sport needs its own phrase. |
| Focus: the bike | "Focus: the bike." `P/planning/planWords.ts:70` | Foco: bike. | Enfoque: bici. | **?** Also "Foco: corrida.", "Foco: natação." / "Enfoque: carrera a pie.", "Enfoque: natación.". ES: "Foco" weighed; "enfoque" follows Focus block. |
| Test week | "Test week:" `P/planning/words.ts:434` | Semana de teste | Semana de test |  |

### Goals and events

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Goal | "Goal" `P/settings/sections.ts:12` | Objetivo | Objetivo | **?** PT keeps "alvo" for a target. In ES both are "objetivo"; "meta" (Latin America) is also a finish line in Spain. |
| Event (a race or a ride to train for) | "Set an event" `P/settings/GoalSection.tsx:393` | Prova | Prueba | ES: "competición" (Spain) and "competencia" (Latin America) differ; "prueba" works in both, so a threshold test is "test", never "prueba". |
| A race (in a source) | "for a race of 5 to 8 hours" `B/words/catalogs/sources.yaml:89` | Prova | Prueba | ES: "de competición" stays for race pace, effort, power and intensity. |
| A event / B event / C event | "B event on Saturday 20 Mar" `P/planning/words.ts:340` | Prova A / Prova B / Prova C | Prueba A / Prueba B / Prueba C | The letter goes after the word. |
| Event (an entry of the Intervals.icu calendar) | "Events to remove" `P/planning/PublishBlock.tsx:174` | Evento | Evento | A different thing from an A event: never "prova" / "prueba" here. |
| Discipline | "Discipline" `P/settings/EventForm.tsx:110` | Modalidade | Disciplina | PT: "disciplina" sounds like a school subject. |
| Half distance | "Half distance" `P/settings/goalWords.ts:30` | Meia distância | Media distancia | "70.3" and "meio Ironman" / "medio Ironman" are what is said; the English avoids the brand here. |
| Full distance | "Full distance" `P/settings/goalWords.ts:31` | Distância completa | Distancia completa | "Ironman" or "full" in speech. ES: "larga distancia" often means this too, and is kept for the methodology. |
| Leg (of a race) | "The legs" `P/RaceDayPage.tsx:105` | Trecho | Segmento | **?** PT: "etapa" is as common and is taken here by the steps of a session. ES: "tramo", "parcial". |
| Race day | "Race day" `P/RaceDayPage.tsx:66` | Dia da prova | Día de la prueba | ES: "día de la carrera" is what is said, and reads as the run's day in a triathlon. Of several, as a heading: "Dias de prova" / "Días de las pruebas", since "días de prueba" are those of a free trial. |
| Marker goal | "Set a marker goal" `P/settings/GoalSection.tsx:407` | Objetivo de limiar | Objetivo de umbral | **?** "Marker" has no natural word in either; what it raises is a threshold. |
| Raise your FTP | "Raise your …" `P/settings/goalWords.ts:83` | Aumentar seu FTP | Subir tu FTP | For a pace or CSS, "melhorar" / "mejorar": a better pace is a lower number. |
| Target (of a marker goal) | "Target: …" `P/settings/goalWords.ts:105` | Alvo | Valor objetivo |  |
| Threshold test | "FTP test" `P/planning/words.ts:424` | Teste (de FTP, de CSS, de ritmo de limiar) | Test (de FTP, de CSS, de ritmo umbral) |  |
| Set aside (a goal, a copy) | "Set aside" `P/settings/GoalSection.tsx:517` | Deixar de lado | Dejar de lado | **?** As a state: "deixado de lado" / "dejado de lado", which agrees with "objetivo", also of an event in the list of earlier goals. "Arquivar" / "archivar" is an option for goals only. |
| Not planned yet | "not planned yet." `P/planning/words.ts:375` | Ainda sem plano | Aún sin plan |  |
| Later (an event further on) | "Later:" `P/planning/planWords.ts:375` | Mais adiante | Más adelante | **?** PT: "mais tarde" is said of hours. |
| Its day is kept free | "its day is kept free" `P/planning/planWords.ts:296` | O dia da prova fica livre | El día de la prueba queda libre |  |
| Priority (of an event) | "Priority A" `P/calendar/sharedCalendarWords.ts:24` | Prioridade A | Prioridad A |  |
| Sprint | "Sprint" `P/settings/eventWords.ts:33` | Sprint | Sprint | A triathlon's format. |
| Olympic | "Olympic" `P/settings/eventWords.ts:34` | Olímpico | Olímpico | **?** A triathlon's format: agrees with "triathlon" / "triatlón". "Distância olímpica" / "Distancia olímpica" weighed. |
| Custom | "Custom" `P/settings/eventWords.ts:37` | Personalizado | Personalizado | A triathlon's format. |
| Format (of a triathlon) | "Format" `P/settings/goalWords.ts:38` | Formato | Formato | "Distância" / "distancia" weighed. |
| Take back (a goal); Taken back. | "Take back" `P/settings/goalSectionWords.tsx:26` | Retomar; Objetivo retomado. | Retomar; Objetivo retomado. | **?** "Reativar" / "Reactivar" weighed (section 4). |
| Past (of a goal) | "past" `P/settings/goalSectionWords.tsx:148` | Já passou | Ya pasó | **?** "Passado" / "pasado" would agree with "objetivo" beside an event, which is feminine. |
| Reached (a target) | "Reached." `P/settings/goalSectionWords.tsx:55` | Alcançado | Alcanzado | **?** "Atingido" / "Logrado" weighed. Agrees with "alvo" / "valor objetivo". |
| Test day | "test day" `P/settings/goalSectionWords.tsx:198` | Dia do teste | Día del test | Before its day, with a colon: "teste em …" would say that the test is on that day, and it is in that week. |
| Earlier goals | "Earlier goals" `P/settings/goalSectionWords.tsx:24` | Objetivos anteriores | Objetivos anteriores | "Passados" / "pasados" weighed: only some of them are. |
| A base (in place of a goal) | "or a base when there is none" `P/settings/goalSectionWords.tsx:18` | Uma base | Una base |  |
| In sight (an event) | "with no event in sight" `P/settings/goalSectionWords.tsx:22` | À vista | A la vista |  |
| Full taper | "an A event gets a full taper" `P/settings/goalFormWords.ts:27` | Polimento completo | Afinamiento completo | Follows Taper. |
| Threshold to raise | "Threshold to raise" `P/settings/goalFormWords.ts:74` | Limiar que você quer melhorar | Umbral que quieres mejorar | **?** The name of a field. "Aumentar" / "subir" weighed: two of the three are paces, where better is lower. "Limiar a melhorar" / "Umbral que mejorar" was the first choice. |
| Optional | "Optional for a triathlon" `P/settings/goalFormWords.ts:25` | Opcional | Opcional |  |
| The plan aims at (an event) | "The plan aims at" `B/words/catalogs/goals.yaml:85` | É feito para | Se hace para | **?** "Tem como objetivo" / "tiene como objetivo" weighed. |
| Earlier (an event, a test week) | "with the earlier test week" `B/words/catalogs/goals.yaml:88` | Que vem antes | Anterior a; que va antes | **?** With what it comes before: "a prova A que vem antes deste objetivo" / "la prueba A anterior a este objetivo". It says "this goal" because the sentence stands under an event and under a marker goal, which differ in gender. |
| The plan towards your A event | "of the plan towards your A event" `B/words/catalogs/goals.yaml:94` | O plano para a sua prova A | El plan para tu prueba A | **?** "Rumo a" / "hacia" weighed. |

### Readiness

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Readiness | "Readiness: green." `P/calendar/Readiness.tsx:7` | Prontidão | Disposición | **?** PT: also Garmin's idea of being ready to train. ES: "disposición para entrenar" at first use; "preparación" would read as training done. |
| Green / Amber / Red | "Readiness: amber." `P/calendar/Readiness.tsx:8` | Verde / Amarela / Vermelha | Verde / Amarilla / Roja | Feminine: agrees with "prontidão" / "disposición". In a sentence: "A prontidão está vermelha" / "La disposición está en rojo" (section 4). "Âmbar" / "ámbar" is right and rare. |
| Not enough data | "not enough data." `P/calendar/Readiness.tsx:10` | Dados insuficientes | Datos insuficientes |  |
| Verdict (of readiness) | "its verdict, the day judged" `B/words/catalogs/coach.yaml:166` | Veredito | Veredicto |  |
| Your usual range | "HRV below your usual range" `B/athlete/recovery.py:69` | Sua faixa habitual | Tu rango habitual | HRV stays; "VFC" exists in both, and watches and apps show both. |
| Wellness data | "No wellness data" `B/athlete/recovery.py:76` | Dados de bem-estar | Datos de bienestar |  |
| Decision support, not a medical judgment. | "Decision support, not a medical judgment." `B/athlete/recovery.py:79` | Apoio à decisão, não avaliação médica. | Apoyo a la decisión, no una valoración médica. | Shown with every verdict: the wording should be accepted word for word. |

### Publishing and sync

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Publish | "Publish" `P/planning/PublishBlock.tsx:235` | Publicar | Publicar | The act on the week. Single items are "sent": "enviar" in both. |
| To send / Already sent | "Already sent" `P/planning/PublishBlock.tsx:172` | A enviar / Já enviados | Por enviar / Ya enviadas |  |
| Check for outside edits | "Check for outside edits" `P/planning/PublishBlock.tsx:406` | Verificar se há edições externas | Comprobar si hay ediciones externas | ES: without "si hay" it said that there are some; "revisar" is as good in Latin America. |
| Turned off (publishing) | "Publishing is turned off on this service" `B/words/catalogs/publishing.yaml:4` | Desativada | Desactivada | "Desligada" / "apagada" weighed. Said by the screen and by the server, in the same words. |
| Remove (an event, a key session) | "Remove" `P/planning/briefWords.tsx:60` | Remover | Quitar | "Excluir" / "eliminar" are Delete's, and an upload's. |
| A session to remove | "A session to remove is locked" `B/words/catalogs/coach.yaml:103` | Um treino a remover | Una sesión que se iba a quitar | **?** ES: "una sesión a quitar" is a calque. |
| Overwrite at the next publish | "Overwrite at the next publish" `P/planning/OutsideAnswers.tsx:101` | Sobrescrever na próxima publicação | Sobrescribir en la próxima publicación |  |
| Acknowledge | "Acknowledge" `P/planning/OutsideAnswers.tsx:112` | Marcar como visto | Marcar como visto | **?** The mark stays and the warning stops; the edit is not undone. Word for word ("reconhecer", "reconocer") says nothing. |
| Sync now | "Sync now" `P/settings/SyncNow.tsx:84` | Sincronizar agora | Sincronizar ahora |  |
| Import history | "Import history" `P/settings/ImportHistory.tsx:132` | Importar histórico | Importar historial |  |
| Copy (of an activity) | "It is not a copy" `P/calendar/WhichCounts.tsx:83` | Cópia | Copia |  |
| Recording | "Which recording counts" `P/calendar/WhichCounts.tsx:63` | Registro | Registro | PT "gravação" and ES "grabación" suggest audio or video. |
| Counted / Not counted | "Not counted" `P/ActivityPage.tsx:474` | Conta / Não conta | Cuenta / No cuenta | The verb avoids agreement. |
| An upload | "From a file you uploaded" `P/calendar/uploadWords.ts:6` | Envio; "um arquivo que você enviou" | Registro subido; "un archivo que subiste" | An activity that came from a file. PT: "enviar" is also what Publish does with single items, so name the file or the "registro" beside it. |
| Remove (an upload) | "Remove this upload" `P/calendar/uploadWords.ts:9` | Excluir | Eliminar | As Delete. It is erased for good: "apagado" / "se borrará". |
| Hide (a workout from Garmin) | "Hide this workout" `P/calendar/garminWords.ts:9` | Ocultar | Ocultar | It leaves the screens and the sums and does not come back; nothing is erased. |
| Destinations | "Destinations" `P/settings/sections.ts:17` | Destinos | Destinos | PT: put to the athlete with step 7 (question 51). |
| Streams (of an activity) | "Streams are already being fetched" `B/api/sync.py:64` | Dados detalhados | Datos detallados | **?** The recordings of a ride, second by second. "Streams" kept as it is, or "séries de dados" / "series de datos", were weighed. Settled with step 7: Settings says the same words. |
| Fetched (streams, laps) | "Laps are already being fetched" `B/api/sync.py:65` | Buscados / buscadas | Se están descargando | **?** The verb is "buscar" / "descargar", in Settings too. |
| API key | "Intervals.icu did not accept the API key" `B/api/intervals.py:35` | Chave de API | Clave de API |  |
| Ids | "Intervals.icu's ids" `B/words/catalogs/coach.yaml:202` | Identificadores | Identificadores |  |
| Sync (the noun) | "A sync is already running" `B/api/sync.py:63` | Sincronização | Sincronización |  |
| Sent / Not sent (a race's leg) | "Not sent to Intervals.icu yet" `B/words/catalogs/race_day.yaml:37` | Enviado / Não enviado | Enviado / No enviado | Agrees with "trecho" / "segmento", masculine: never after a feminine noun. |
| Published / Not published | "Not published" `P/calendar/plannedSessionWords.ts:52` | Publicado / Não publicado | Publicada / No publicada | Of a session. "Published on": "Publicado em" / "Publicada el". |
| Flagged | "Flagged in the recording" `P/calendar/activityPageWords.ts:24` | Sinalizado / Sinalizada | Señalado / Señalada | **?** What a check does to part of a recording. "Marcar" is taken by "Marcar como visto". |
| Hatched (a flagged stretch on a chart) | "Hatched stretches" `P/calendar/recordingWords.ts:28` | Hachurado | Rayado |  |
| No reading | "no reading" `P/calendar/recordingWords.ts:20` | Sem leitura | Sin lectura | Where a sensor gave nothing. |
| Pause (in a recording) | "is a pause or a stretch" `P/calendar/recordingWords.ts:27` | Pausa | Pausa |  |
| Not found on the recording | "Not found on the recording." `P/calendar/recordingWords.ts:129` | Não encontrado no registro. | No se encontró en el registro. | Of a repeat. ES: a verb, to avoid agreement. |
| Shaded boxes (the planned work on a chart) | "The shaded boxes" `P/calendar/recordingWords.ts:141` | Áreas sombreadas | Áreas sombreadas | "Caixas" / "recuadros" weighed. Not "hachurado" / "rayado", which is a flagged stretch. |
| What the rides show (a section of Settings) | "What the rides show in Settings" `B/words/catalogs/sessions.yaml:64` | O que os pedais mostram | Lo que muestran las sesiones en bici | **?** PT: "pedais" is first the bike's pedals; "pedaladas" weighed. The heading in Settings, "What your rides show", says the same, held by a test. The runs' and the swims': "O que as corridas mostram", "O que os treinos de natação mostram" / "Lo que muestran las sesiones de carrera", "Lo que muestran las sesiones de natación". |
| Attempt (of a sync) / Try (at Garmin) | "The last attempt failed" `P/settings/intervalsWords.ts:49` | Tentativa | Intento | As Too many attempts. "Each try" is "Todas as tentativas" / "Todos los intentos". |
| Ask about (a period, of Intervals.icu) | "The last sync asked about" `P/settings/intervalsWords.ts:79` | Consultar | Consultar | "Perguntar por" / "preguntar por" weighed. |
| History import (the noun) | "last history import" `P/settings/intervalsWords.ts:44` | Importação do histórico | Importación del historial |  |
| Connected / Not connected (a figure) | "Connected" `P/settings/intervalsWords.ts:19` | Ativa / Inativa | Activa / Inactiva | Under "Conexão" / "Conexión", and agrees with it. "Conectado" would read as the athlete's gender. The coach's connection says the same. |
| Connected with (a key) | "Connected with the API key" `P/settings/apiKeyWords.ts:74` | Conexão feita com | Conexión hecha con | "Conectado com" / "conectado con" weighed: it agrees with the athlete. |
| Set on the server (a key) | "set on the server" `P/settings/apiKeyWords.ts:79` | Definida no servidor | Definida en el servidor |  |
| Encrypted | "stored encrypted" `P/settings/apiKeyWords.ts:17` | Com criptografia | Cifrada | PT: "criptografada" weighed. |
| Daily series (the figure) | "Daily series" `P/settings/intervalsWords.ts:26` | Histórico diário de carga | Historial diario de carga | As Series up to. |
| Wait for (streams, laps, numbers) | "waits for its streams" `P/settings/waitsWords.ts:12` | Aguardar | Esperar | PT: "esperar" weighed. |
| What waits / What is left | "carries on with what waits" `P/settings/syncWords.ts:80` | O que está à espera / O que resta | Lo que está pendiente / Lo que queda | PT: "pendente" weighed; "o que falta" is what is missing. |
| Come in (data) | "Nothing has come in yet" `P/settings/intervalsWords.ts:30` | Chegar | Llegar |  |
| Bring in | "It brings in" `P/settings/syncWords.ts:51` | Trazer | Traer |  |
| Finished (a sync) | "not everything could be finished" `P/settings/syncWords.ts:18` | Concluído; "não foi possível concluir" | Terminado; "no se pudo terminar" |  |
| Carry on | "Sync now carries on" `P/settings/syncWords.ts:58` | Continuar | Continuar |  |
| Reason (before a sentence of the server) | "The last attempt failed" `P/settings/intervalsWords.ts:49` | Motivo: | Motivo: | The English has a colon alone. The word of Why, too. |
| Pass on (Garmin's activities, by Intervals.icu) | "no longer passes on" `P/settings/intervalsWords.ts:46` | Repassar | Transmitir | "Enviar" weighed. |
| No longer there (activities) | "no longer there" `P/settings/intervalsWords.ts:56` | Que não estão mais lá | Que ya no están allí |  |
| Missing from Intervals.icu | "missing from Intervals.icu" `B/words/catalogs/sync.yaml:7` | Que faltam no Intervals.icu | Que faltan en Intervals.icu | "Que não estão no" / "que no están en" weighed. |
| Gone (accepted as) | "gone" `P/settings/missingWords.tsx:28` | Não existe mais / Não existem mais | Ya no existe / Ya no existen | A fact the athlete accepts, not a deletion asked for. |
| Deletions | "confirm the deletions" `B/words/catalogs/sync.yaml:11` | Exclusões | Eliminaciones | As Delete. |
| Stored (activities) | "activities stored for this period" `B/words/catalogs/sync.yaml:7` | Salvas | Guardadas |  |
| Wellness day | "New wellness days" `P/settings/intervalsWords.ts:58` | Dia com dados de bem-estar | Día con datos de bienestar | "Dia de bem-estar" weighed. |
| Scheduled (a fetch) | "the next scheduled fetch" `P/settings/garminDoorWords.ts:115` | Programada | Programada | PT: "agendada" weighed. |
| Let in (by Garmin) | "let in" `P/settings/garminDoorWords.ts:13` | Deixar entrar; entrada permitida | Dejar entrar; entrada permitida | "Acesso" / "acceso" weighed. |
| Fetch (from Garmin, the noun) | "The fetch stopped" `P/settings/garminDoorWords.ts:52` | Busca | Descarga | The noun of Fetched. ES: also in "semana de descarga", which is another thing. |
| Fetched from Garmin (a workout) | "fetched from Garmin" `P/settings/garminDoorWords.ts:132` | Trazido do Garmin | Traído de Garmin | As Bring in, not the verb of Fetched. |
| Access (Garmin's, given for a day) | "the access it had given" `P/settings/garminDoorWords.ts:56` | Acesso | Acceso | What Garmin gave. That the server got in is Let in. |
| End (a key) | "The Garmin key ends on" `P/settings/garminDoorWords.ts:92` | Vencer | Vencer |  |
| Usable (an answer) | "no usable answer" `P/settings/garminDoorWords.ts:17` | Utilizável | Utilizable |  |
| Exported from | "exported from Garmin Connect" `P/settings/filesWords.ts:9` | Exportado do | Exportado de |  |
| Kept (a file) | "The file itself is not kept" `P/settings/filesWords.ts:9` | Salvo | Se guarda | PT: "guardado" weighed. |
| Waiting. (a file) | "Waiting." `P/settings/filesWords.ts:13` | Aguardando. | En espera. |  |
| Damaged (a file) | "This file is damaged" `B/words/catalogs/files.yaml:14` | Danificado | Dañado | "Corrompido" / "corrupto" weighed. |
| Too large (a file) | "This file is too large" `B/words/catalogs/files.yaml:5` | Grande demais | Demasiado grande |  |
| Device | "the clock of the device" `B/words/catalogs/files.yaml:23` | Dispositivo | Dispositivo | PT: "aparelho" weighed. |
| Clock (of a device) | "Check the clock" `B/words/catalogs/files.yaml:23` | A data e a hora | La fecha y la hora | **?** "Relógio" / "reloj" reads as the watch. |
| The setup | "The setup" `P/settings/destinationsWords.tsx:13` | O que configurar | Qué configurar | "A configuração" / "La configuración" weighed: in ES it is the name of the Settings screen. |
| Turn on (an option) | "turn on “Upload planned workouts”" `P/settings/destinationsWords.tsx:17` | Ativar | Activar | As Turned off. |
| Subscribe (a calendar, to an address) | "Subscribe Google Calendar" `P/settings/destinationsWords.tsx:19` | Assinar | Suscribir | **?** PT: "assine no Google Calendar o endereço"; "inscreva o Google Calendar no endereço" weighed. |
| Export address | "the export address of" `P/settings/destinationsWords.tsx:19` | Endereço de exportação | Dirección de exportación |  |

### Days and time

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Week of (23 Nov 2026) | "Week of" `P/planning/OutlineSection.tsx:84` | Semana de | Semana del | "Semana de 23 de nov. de 2026". |
| Today | "Today" `P/CalendarPage.tsx:71` | Hoje | Hoy |  |
| This week and next | "This week and next" `P/planning/sectionWords.ts:13` | Esta semana e a próxima | Esta semana y la próxima |  |
| Monday … Sunday | "Monday" `P/settings/weekdays.ts:5` | segunda-feira … domingo | lunes … domingo | Small letters inside a sentence in both. Short: "seg.", "ter." / "lun.", "mar.". PT may drop "-feira" on cards. After "Done on" and "Planned for" the day is whole: see the row Done on. |
| Time planned / Time done | "Time planned" `P/calendar/Matched.tsx:278` | Tempo planejado / Tempo feito | Tiempo planificado / Tiempo hecho |  |
| Planned time | "The week's planned time is more than" `B/words/catalogs/rules.yaml:103` | Tempo planejado | Tiempo planificado | Follows Time planned. |
| At / From … to … (a moment of a recording) | "No heart rate was read at" `P/calendar/activityPageWords.ts:182` | Aos 0:10:15 / de … a … | A los 0:10:15 / de … a … | Counted from the start of the recording. Not "em" / "en". |
| Time (on a recording's clock) | "Time" `P/calendar/recordingWords.ts:33` | Tempo | Tiempo | The head of a table's column. Not the time of day, "hora" in both. |
| Start and end (of a repeat) | "Start and end" `P/calendar/recordingWords.ts:118` | Início e fim | Inicio y fin | On the recording's clock. "No relógio" / "en el reloj" weighed: it reads as the watch. |
| Done on (a weekday) | "Done on" `P/calendar/cardWords.tsx:28` | Feito na quinta, Feito no sábado | Hecha el jueves | The weekday is whole, without "-feira" in PT on a card. ES: "el mar" would be the sea. "Planned for": "Planejado para quinta" / "Planificada para el jueves". |
| No activity | "No activity" `P/calendar/sharedCalendarWords.ts:27` | Nenhuma atividade | Ninguna actividad | **?** Of a day or a week. "Sem atividades" / "Sin actividades" weighed. |
| Later in the week | "moves later in the week" `B/words/catalogs/adapt.yaml:9` | Mais adiante na semana | Más adelante en la semana | "Mais tarde" / "más tarde" reads as later the same day. |
| Named by its Monday | "A week is named by its Monday" `B/words/catalogs/report.yaml:47` | Indicada pela segunda-feira dela | Se indica por su lunes | **?** Of a week. "Identificada" / "se identifica" weighed. |
| The week after it | "makes the week after it now" `B/words/catalogs/report.yaml:61` | A semana seguinte | La semana siguiente | **?** After the week of a report. "It" is left out. Next week, from today, is "a próxima semana" / "la próxima semana". |
| Time zone | "Time zone" `P/settings/profileWords.ts:22` | Fuso horário | Zona horaria | ES: "huso horario" weighed. |
| At most … ahead | "can be at most two years ahead" `B/words/catalogs/goals.yaml:15` | Daqui a no máximo … (an event); com no máximo … de antecedência (a day set) | Dentro de … como máximo; con … de antelación como máximo | **?** "À frente" / "por delante" weighed. |
| On your own clock | "The times are on your own clock" `P/settings/availabilityWords.ts:20` | No seu horário local | En tu hora local | **?** "Relógio" / "reloj" reads as the watch. |
| Start / End (of a window) | "Start of window 2" `P/settings/windowRowsWords.tsx:17` | Início / Fim | Inicio / Fin | As Start of a session. |

### Screens and buttons

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Calendar | "Calendar" `S/layout/screens.ts:17` | Calendário | Calendario |  |
| Planning | "Planning" `S/layout/screens.ts:18` | Planejamento | Planificación |  |
| Statistics | "Statistics" `S/layout/screens.ts:19` | Estatísticas | Estadísticas |  |
| Settings | "Settings" `S/layout/screens.ts:20` | Configurações | Configuración | ES: "Ajustes" in Spain; "configuración" is understood in both. |
| Coach | "Coach" `P/settings/sections.ts:16` | Treinador | Entrenador | **?** "Coach" is said in both and has no gender by itself; in Brazil it also brings the life coach to mind. The app's name stays in English. |
| Profile / Preferences | "Preferences" `P/settings/sections.ts:14` | Perfil / Preferências | Perfil / Preferencias |  |
| Language | "Language" `P/settings/sectionWords.ts:12` | Idioma | Idioma | **?** PT: "língua" and ES: "lengua" weighed: "idioma" is what settings screens say. |
| English, Portuguese, Spanish (in the choice of a language) | "Português" `P/settings/languageWords.ts:31` | English, Português, Español | English, Português, Español | Each by its own name in every language. "Português (Brasil)" weighed. |
| History | "History" `P/planning/HistoryPart.tsx:54` | Histórico | Historial |  |
| Data check | "Data check: rides" `P/statistics/ridesCheckWords.ts:13` | Conferência dos dados (plural: conferências dos dados) | Comprobación de datos (plural: comprobaciones de datos) | **?** "Verificação" / "verificación" weighed: it is the cross-check of Settings (section 4). |
| Generate | "Generate" `P/planning/GenerateBlock.tsx:213` | Gerar | Generar |  |
| Generate again | "Generate again" `P/planning/GenerateBlock.tsx:212` | Gerar de novo | Generar de nuevo | Replaces the whole week. Must stay apart from Make again. |
| Make again | "Make again" `P/planning/MakeAgain.tsx:39` | Refazer | Rehacer | Keeps what is locked and what was done. |
| Adapt the rest of this week | "Adapt the rest of this week" `P/planning/AdaptWeek.tsx:45` | Adaptar o resto desta semana | Adaptar el resto de esta semana |  |
| Preview | "Preview" `P/planning/editFields.tsx:292` | Pré-visualizar | Previsualizar | As a noun: "pré-visualização" / "vista previa". |
| Apply | "Apply" `P/planning/ImpactPanel.tsx:98` | Aplicar | Aplicar |  |
| The change (what Apply applies) | "You can apply the change anyway." `P/planning/violationWords.ts:18` | A alteração | El cambio | As "alterações feitas à mão" / "cambios hechos a mano". The editor and the history say it too. |
| Swap with… | "Swap with…" `P/planning/words.ts:305` | Trocar com… | Intercambiar con… | PT "trocar" alone could mean replace: keep "com". |
| Replace | "Replace" `P/planning/words.ts:306` | Substituir | Reemplazar | ES: "sustituir" in Spain; both understood. Of a whole week: "Substituir a semana" / "Reemplazar la semana". Of a key: "Substituir chave" / "Reemplazar clave". |
| Skip | "Skip" `P/planning/words.ts:309` | Pular | Omitir |  |
| Lock / Unlock | "Lock" `P/planning/words.ts:311` | Travar / Destravar | Bloquear / Desbloquear |  |
| Delete | "Delete" `P/planning/words.ts:310` | Excluir | Eliminar |  |
| Keep it (the answer that changes nothing) | "Keep it" `P/calendar/uploadWords.ts:13` | Manter | Conservar | Beside Remove or Replace. Of a week: "Manter a semana" / "Mantener la semana". |
| Undo / Revert | "Undo" `P/planning/HistoryPart.tsx:181` | Desfazer / Reverter | Deshacer / Revertir | Two words on purpose: Undo is for the newest change. |
| Save / Cancel / Close | "Save" `P/settings/EventForm.tsx:295` | Salvar / Cancelar / Fechar | Guardar / Cancelar / Cerrar |  |
| The page starts again (when a language is saved) | "starts the page again" `P/settings/languageWords.ts:10` | A página recomeça | La página vuelve a empezar | **?** "Recarrega" / "se recarga" weighed: the page is not loaded again. |
| A new version (of the application) is out / Reload | "A new version is out." `S/layout/frameWords.ts:15` | Saiu uma versão nova / Recarregar | Hay una versión nueva / Recargar | Here the page is loaded again, so "recarregar" is the word. |
| Log in / Log out | "Log out" `S/layout/AppShell.tsx:86` | Entrar / Sair | Iniciar sesión / Cerrar sesión |  |
| Ask the coach about this | "Ask the coach about this" `S/layout/coach/AskAboutThis.tsx:6` | Perguntar ao treinador sobre isto | Preguntar al entrenador sobre esto |  |
| Account | "no API key is set for this account" `B/api/intervals.py:31` | Conta | Cuenta |  |
| The server is waking up | "Waking the server up." `S/components/sharedWords.ts:8` | O servidor está iniciando | El servidor se está iniciando | "Acordando" / "despertando" read as a joke. |
| Try again | "Try again" `S/components/sharedWords.ts:6` | Tentar de novo (button); "Tente de novo" in a sentence | Intentar de nuevo (button); "Inténtalo de nuevo" in a sentence | **?** ES: "Reintentar" is shorter. |
| The owner (of the installation) | "The owner can leave this empty." `P/loginWords.ts:8` | A conta principal | La cuenta principal | **?** "O dono" / "el propietario" agree with a gender. The login page says "Na conta principal, este campo pode ficar vazio." |
| Too many attempts | "Too many attempts." `P/loginWords.ts:12` | Muitas tentativas | Demasiados intentos |  |
| Not logged in | "Not logged in" `B/auth/session.py:20` | Entre na sua conta | Inicia sesión | From rule 2. |
| Screens (the navigation's name, for a screen reader) | "Screens" `S/layout/frameWords.ts:7` | Telas | Pantallas |  |
| On this page | "On this page" `S/components/sharedWords.ts:11` | Nesta página | En esta página |  |
| Chart | "Moment shown in the charts" `P/calendar/recordingWords.ts:21` | Gráfico | Gráfico |  |
| Show the route | "Show the route" `P/calendar/recordingWords.ts:334` | Mostrar o percurso | Mostrar el recorrido | A button. Follows Route. |
| Untitled | "Untitled" `P/calendar/sharedCalendarWords.ts:11` | Sem título | Sin título | On the page only: the coach is given the English. |
| Untitled ride, run, swim, activity | "Untitled ride" `P/statistics/checksWords.ts:49` | Pedal, Corrida, Treino de natação, Atividade sem título | Sesión en bici, Sesión de carrera, Sesión de natación, Actividad sin título | "Sem nome" / "sin nombre" weighed. ES: "Carrera sin título" reads as a race. |
| Change (a session; its length, its level) | "Change length" `P/planning/editorWords.ts:159` | Alterar; Alterar a duração, Alterar o nível | Modificar; Modificar la duración, Modificar el nivel | "Mudar" / "cambiar" weighed. As Changed by hand. The article keeps it from reading as a label. |
| Move | "Move" `P/planning/editorWords.ts:156` | Mover | Mover | "Mudar de dia" / "cambiar de día" weighed: the start can change alone. |
| Add a session | "Add a session" `P/planning/editorWords.ts:23` | Adicionar um treino | Añadir una sesión | ES: "agregar" in Latin America. |
| Actions (for a session) | "Actions for" `P/planning/editorWords.ts:16` | Ações do treino: … | Acciones de la sesión: … | **?** For a screen reader. "Ações para" / "Acciones para" weighed. |
| Commands (of the editor) | "the commands it chose" `B/words/catalogs/coach.yaml:199` | Comandos | Comandos | What the coach chose, in the list of what is sent. |
| Editor | "through the editor" `B/words/catalogs/coach.yaml:199` | Editor | Editor |  |
| Choose a … (the empty choice of a field) | "Choose a day" `P/planning/editorWords.ts:30` | Escolha um … | Elige un … | **?** In the imperative, since it instructs and is not a button. "Selecione" / "selecciona" weighed. |
| The removal (of a week's sessions) | "Preview the removal" `P/planning/editorWords.ts:56` | A remoção | Lo que se quita | ES: "la eliminación" is the noun of Delete, and "la retirada" is odd here. |
| Now / After (the sides of a change) | "Now" `P/planning/changeWords.ts:15` | Agora / Depois | Ahora / Después | "Atual" / "actual" agree with nothing here; "após" / "tras" cannot stand alone. |
| What this changes | "What this changes" `P/planning/previewWords.ts:13` | O que esta alteração muda | Lo que modifica este cambio | **?** "O que muda" / "Lo que cambia" is shorter. |
| Previewed | "no longer as it was previewed" `B/words/catalogs/editor.yaml:89` | Na pré-visualização | En la vista previa | "Pré-visualizada" / "previsualizada" weighed: heavy. |
| In a change of its own | "made again in a change of its own" `B/words/catalogs/editor.yaml:62` | Em uma alteração separada | En un cambio aparte | Of a week made again, of thresholds applied and of a revert. |
| On its own (a revert) | "A change is reverted on its own" `B/words/catalogs/editor.yaml:50` | A reversão de uma alteração é feita em uma alteração separada | La reversión de un cambio se hace en un cambio aparte | "Separadamente" / "por separado" was read as separate from what. |
| Moved, Swapped, Replaced, Unlocked, Added (kinds of change) | "Moved" `P/planning/historyWords.ts:95` | Movido, Trocado, Substituído, Destravado, Adicionado | Movida, Intercambiada, Reemplazada, Desbloqueada, Añadida | What became of the session, which the word agrees with. Skipped, Deleted and Locked follow their own rows. |
| Resized / Changed the level (kinds of change) | "Resized" `P/planning/historyWords.ts:105` | Duração alterada / Nível alterado | Duración modificada / Nivel modificado | "Redimensionado" is not said of a session. |
| Made again (a week, as a kind of change) | "Made again" `P/planning/historyWords.ts:113` | Semana refeita | Semana rehecha | **?** "Refeita" / "rehecha" alone would not say of what, beside words of a session. |
| Used the coach's sessions (a kind of change) | "Used the coach's sessions" `P/planning/historyWords.ts:116` | Treinos do treinador aplicados | Sesiones del entrenador aplicadas | "Usados" / "usadas" sounded second-hand. |
| Reverted (a change); the act | "Reverted" `P/planning/historyWords.ts:31` | Alteração revertida; reversão | Cambio revertido; reversión | **?** The mark names the change, since it stands beside words that agree with the session. The act: "Reversão da alteração de …" / "Reversión del cambio del …". "Desfeita" / "deshecho" is Undo's. |
| Drafted by the coach | "Drafted by the coach." `P/planning/historyWords.ts:152` | Alteração redigida pelo treinador | Cambio redactado por el entrenador | **?** "Rascunho do treinador" / "Borrador del entrenador" called an applied change a draft (section 4). |
| Proposed by the rules | "Proposed by the rules." `P/planning/historyWords.ts:152` | Alteração proposta pelas regras | Cambio propuesto por las reglas | Names the change, as Reverted does. |
| Proposed a change; the coach's change | "Proposed a change" `B/words/catalogs/coach.yaml:141` | Propôs uma alteração; a alteração proposta pelo treinador | Propuso un cambio; el cambio propuesto por el entrenador | "A alteração do treinador" could be a change of coach. |
| A later change | "A later change also changed" `P/planning/historyWords.ts:40` | Uma alteração posterior | Un cambio posterior | "Mais recente" / "más reciente" weighed. |
| Replaced since (a plan) | "replaced since." `P/planning/historyWords.ts:23` | Substituída depois | Reemplazada después | **?** Of a week: feminine. "Desde então" / "desde entonces" say something that lasts. |
| Before (a side) / Not there | "Not there" `P/planning/historyWords.ts:44` | Antes / Não existia | Antes / No existía | **?** In the past: it stands under Before alone. "Não estava lá" / "no estaba" weighed. |
| Look at it in Settings | "Look at it in" `P/planning/reportBlockWords.tsx:49` | Ver em Configurações | Ver en Configuración | ES: "consultar" weighed. |
| Files | "Files" `P/settings/sectionWords.ts:10` | Arquivos | Archivos | ES: "ficheros" is said in Spain. |
| Saved. (said once it is) | "Saved." `P/settings/settingsWords.ts:14` | Salvo. | Guardado. | **?** Of anything saved, so it agrees with nothing. Of the API key: "Chave salva." / "Clave guardada.", and "Chave removida." / "Clave quitada." for Removed. |
| Ticked (a box) | "ticked here" `P/settings/profileWords.ts:13` | Marcado | Marcado |  |
| Turns (of the coach) | "Turns today" `P/settings/coachWords.ts:20` | Mensagens | Mensajes | **?** "Turnos" reads as shifts in PT. The limit counts the athlete's messages to the coach (section 4). |
| Provider | "Provider" `P/settings/coachWords.ts:17` | Provedor | Proveedor | Of the coach's model. PT: "fornecedor" weighed. |
| Whoever hosts the application | "whoever hosts the application" `P/settings/coachWords.ts:23` | Quem hospeda o aplicativo | Quien aloja la aplicación | Agrees with no gender. |
| The engine | "in the shape the engine reads" `B/words/catalogs/coach.yaml:82` | O aplicativo | La aplicación | "O motor" / "el motor" would be read as a machine's. |
| Not in the shape … reads | "is not in the shape the engine reads" `B/words/catalogs/coach.yaml:82` | Não está no formato que o aplicativo lê | No tiene el formato que lee la aplicación |  |
| The header (of the page) | "in the panel the header opens" `P/settings/coachWords.ts:10` | O cabeçalho | El encabezado | **?** "O topo da página" / "la parte superior", and in ES "la cabecera", weighed. |
| By itself (the coach changes nothing) | "changes nothing itself" `P/settings/coachWords.ts:10` | Por conta própria | Por su cuenta | "Ele mesmo" / "él mismo" weighed. |
| Where you stand | "Reading where you stand" `B/words/catalogs/coach.yaml:120` | Sua situação atual | Tu situación actual | "Em que ponto você está" / "en qué punto estás" weighed. |
| Coach panel | "Coach panel" `S/layout/coach/panelWords.ts:13` | Painel do treinador | Panel del entrenador | For a screen reader. |
| New conversation / Earlier conversations | "New conversation" `S/layout/coach/panelWords.ts:14` | Nova conversa / Conversas anteriores | Nueva conversación / Conversaciones anteriores |  |
| Stop, Stopping (a reply) | "Stopping" `S/layout/coach/panelWords.ts:43` | Interromper, Interrompendo | Detener, Deteniendo la respuesta | The server says "Você interrompeu o treinador" / "Detuviste al entrenador". |
| Thinking, still answering (the coach) | "The coach is thinking" `S/layout/coach/panelWords.ts:43` | Está pensando, ainda está respondendo | Está pensando, todavía está respondiendo |  |
| Ask it to go on | "Ask it to go on." `B/words/catalogs/coach.yaml:6` | Peça a ele para continuar | Pídele que continúe | "It" is the coach. |
| Left unfinished (a reply) | "This answer was left unfinished" `B/words/catalogs/coach.yaml:15` | Ficou incompleta | Quedó incompleta |  |
| Interrupted by an error (a reply) | "was interrupted by an error on the server" `B/words/catalogs/coach.yaml:52` | Foi interrompida por um erro | Se interrumpió por un error |  |
| Declined to answer (the model) | "The model declined to answer this" `B/words/catalogs/coach.yaml:35` | Se recusou a responder | Se negó a responder |  |
| Did not accept (the API key) | "did not accept the API key" `B/words/catalogs/coach.yaml:23` | Não aceitou | No aceptó | As Intervals.icu's sentence. |
| Rate limit | "The model provider's rate limit was reached" `B/words/catalogs/coach.yaml:26` | Limite de solicitações | Límite de solicitudes | **?** Of the model's provider. |
| Overloaded (the provider) | "The model provider is overloaded" `B/words/catalogs/coach.yaml:29` | Sobrecarregado | Sobrecargado |  |
| Did not give (a number) | "The application did not give this number" `S/layout/coach/panelWords.ts:65` | Não forneceu | No proporcionó | Several numbers are joined by "; ", since a decimal has a comma. |
| Check it before you rely on it | "Check it before you rely on it." `S/layout/coach/panelWords.ts:65` | Confira-o antes de confiar nele | Compruébalo antes de confiar en él | Of a number. |
| Attached workouts | "Attached workouts" `S/layout/coach/panelWords.ts:96` | Treinos anexados | Entrenamientos adjuntos | A planned session or an activity, so "entrenamiento" and not "sesión" in ES. |
| Workouts it points at (a message) | "Workouts it points at" `S/layout/coach/panelWords.ts:97` | Treinos a que a mensagem se refere | Entrenamientos a los que se refiere el mensaje | **?** For a screen reader. |
| No longer there (an attached workout) | "is no longer there" `B/words/catalogs/coach.yaml:62` | Não está mais disponível | Ya no está disponible |  |
| Use this week | "Use this week" `S/layout/coach/draftWords.tsx:87` | Usar esta semana | Usar esta semana | The button of the coach's sessions. |
| How it went | "How it went" `P/calendar/checkInWords.ts:6` | Como foi | Cómo fue | The section of a workout's page that asks about it. |
| How did it go? / Rate it | "How did it go?" `P/calendar/cardWords.tsx:36` | Como foi? | ¿Cómo fue? | The link of the card to How it went. "Rate it" is the short one, for the month's narrow cell, where Portuguese and Spanish keep the same words. |
| Answer / Change / Remove (how it went) | "Answer" `P/calendar/checkInWords.ts:13` | Responder / Alterar / Remover | Responder / Modificar / Quitar | With no answer: "Ainda sem resposta." / "Aún sin respuesta.". |

### Statistics

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Thresholds over time | "Thresholds over time" `P/statistics/thresholdsOverTimeWords.tsx:11` | Limiares ao longo do tempo | Umbrales a lo largo del tiempo | The heading. "Histórico de limiares" / "historial de umbrales" weighed. |
| Volume | "Volume" `P/statistics/volumeWords.ts:6` | Volume | Volumen | The heading: the hours and the load of each week. |
| Show (hours or load) | "Show" `P/statistics/volumeWords.ts:8` | Mostrar | Mostrar | Before the choice between the two. |
| Hours | "Hours" `P/statistics/volumeWords.ts:9` | Horas | Horas |  |
| Strength | "Strength" `P/statistics/volumeWords.ts:14` | Força | Fuerza | A part of the week's volume. The Calendar names the session by its type: Weight training. |
| Other (any other sport) | "Other" `P/statistics/volumeWords.ts:15` | Outros | Otros | Agrees with "esportes" / "deportes". |
| Other (an activity) | "Other" `P/statistics/heartRateCheckWords.ts:51` | Outra | Otra | Under Kind, in a data check. Agrees with "atividade" / "actividad". "Outro tipo" / "otro tipo" weighed. |
| Total | "Total" `P/statistics/volumeWords.ts:16` | Total | Total |  |
| Period | "Period" `P/statistics/weeksWords.ts:7` | Período | Periodo | ES: "período" is also correct. |
| All (the whole period) | "All" `P/statistics/fitnessWords.ts:11` | Tudo | Todo | "Todo o histórico" / "todo el historial" weighed. |
| Bars | "Bars" `P/statistics/weeksWords.ts:13` | Barras | Barras | Before the choice of what a bar stands for. |
| Each week | "Each week" `P/statistics/weeksWords.ts:14` | Cada semana | Cada semana |  |
| Four weeks | "Four weeks" `P/statistics/weeksWords.ts:15` | Quatro semanas | Cuatro semanas | A week together with the three before it. |
| (under way) | "(under way)" `P/statistics/weeksWords.ts:20` | (em andamento) | (en curso) | After the name of the week that holds today. |
| Week shown | "Week shown" `P/statistics/weeksWords.ts:21` | Semana mostrada | Semana mostrada |  |
| Back to this week | "Back to this week" `P/statistics/weeksWords.ts:23` | Voltar a esta semana | Volver a esta semana |  |
| Back to the last day / Back to today | "Back to the last day" `P/statistics/fitnessWords.ts:16` | Voltar ao último dia / Voltar a hoje | Volver al último día / Volver a hoy | "Ir para o último dia" / "ir al último día" weighed. |
| Show as table | "Show as table" `P/statistics/weeksWords.ts:24` | Mostrar como tabela | Mostrar como tabla |  |
| Hide the table | "Hide the table" `P/statistics/weeksWords.ts:25` | Ocultar a tabela | Ocultar la tabla |  |
| Sessions done as planned | "Sessions done as planned" `P/statistics/complianceWords.ts:10` | Treinos feitos como planejado | Sesiones hechas según lo planificado | The heading. Follows Done as planned. |
| Not judged yet | "Not judged yet" `P/statistics/complianceWords.ts:20` | Ainda não avaliado | Aún sin evaluar | A session the matching gives no class yet. |
| Judged (sessions) | "judged" `P/statistics/complianceWords.ts:17` | Avaliado / Avaliados | Evaluada / Evaluadas | **?** A session that has a class. Agrees with "treino" (m) in PT and "sesión" (f) in ES. It could read as a judgment of the athlete. |
| All (sessions) | "All" `P/statistics/complianceWords.ts:13` | Todos | Todas | Agrees with "treinos" / "sesiones". |
| Share | "Share" `P/statistics/complianceWords.ts:30` | Percentual | Porcentaje | **?** The sessions done as planned out of those judged, as a percent. |
| Class (of a session) | "Sessions by week and class" `P/statistics/complianceWords.ts:31` | Classe | Clase | **?** Done as planned, Partial, Exceeded or Missed. ES: "clase" is also a lesson. |
| Unplanned activities | "Unplanned activities" `P/statistics/complianceWords.ts:21` | Atividades fora do plano | Actividades fuera del plan | Follows Unplanned. |
| Benchmarks (a section) | "Benchmarks" `P/statistics/benchmarksSectionWords.tsx:13` | Pedais de referência | Sesiones de referencia en bici | **?** The heading: the benchmark rides done. Follows Benchmark ride. |
| Steady hour | "the steady hour of one benchmark ride" `P/statistics/benchmarksSectionWords.tsx:31` | A hora constante | La hora constante | **?** The hour of a benchmark ridden at one power. Follows Steady work. |
| On the line | "is on the line only when" `P/statistics/benchmarksSectionWords.tsx:42` | Fica na linha / está na linha | Está en la línea | **?** Of a ride drawn on the chart of its series. The server's sentences say the same. |
| Left off the line | "Left off the line" `P/statistics/benchmarksSectionWords.tsx:52` | Fora da linha | Fuera de la línea | **?** The head of a column of reasons. In a sentence, "ficou de fora" / "quedó fuera", as Left out. |
| Power held | "Power held" `P/statistics/benchmarksSectionWords.tsx:51` | Potência mantida | Potencia mantenida | **?** The mean power of the steady hour. |
| Intensity | "Intensity" `P/statistics/distributionWords.ts:20` | Intensidade | Intensidad | The heading: the time of each week in the three zones. |
| Counted by | "Counted by" `P/statistics/distributionWords.ts:22` | Contado por | Contado por | Before the choice between the two ways of counting. |
| Power and pace | "Power and pace" `P/statistics/distributionWords.ts:23` | Potência e ritmo | Potencia y ritmo | One of the two ways. The other is Heart rate, in full. |
| Sport | "Sport" `P/statistics/distributionWords.ts:25` | Esporte | Deporte | Before the choice of a sport. |
| All (sports) | "All" `P/statistics/distributionWords.ts:26` | Todos | Todos | Agrees with "esportes" / "deportes". |
| Four weeks to (a day) | "Four weeks to" `P/statistics/distributionWords.ts:28` | Quatro semanas até | Cuatro semanas hasta el |  |
| Rides by power | "rides by power" `P/statistics/distributionWords.ts:143` | bike por potência | bici por potencia | **?** Names the sport, and not its rides as the English does ("pedais", "salidas"). |
| Runs by pace | "runs by pace" `P/statistics/distributionWords.ts:144` | corrida por ritmo | carrera por ritmo |  |
| Pool swims by their laps | "pool swims by their laps" `P/statistics/distributionWords.ts:145` | natação em piscina por voltas | natación en piscina por vueltas | **?** Follows Laps (of the pool), which may be read as lengths. |
| By heart rate | "by heart rate" `P/statistics/distributionWords.ts:31` | por frequência cardíaca | por frecuencia cardíaca |  |
| Done (time in the zones) | "Done" `P/statistics/distributionWords.ts:32` | Feito | Hecho | The name of a row, above Planned, Aim and Range. |
| Time counted | "Time counted" `P/statistics/distributionWords.ts:35` | Tempo contado | Tiempo contado |  |
| Nothing counted this way | "Nothing counted this way this week." `P/statistics/distributionWords.ts:37` | Nada foi contado desta forma | No se contó nada de esta forma |  |
| Not counted this way | "Not counted this way" `P/statistics/distributionWords.ts:43` | Não contado desta forma | No contado de esta forma | **?** Before the list of activities left out. Agrees with none of them: it is said of the time. |
| Too little counted (a fainter bar) | "Too little of the time trained was counted this way to rely on these shares" `P/statistics/distributionWords.ts:41` | Do tempo treinado, foi contado desta forma muito pouco para confiar nestas proporções | Del tiempo entrenado, se contó de esta forma muy poco para fiarse de estas proporciones | **?** The whole sentence. "Shares" is "proporções" / "proporciones" here, and "Percentual" / "Porcentaje" for Share. |
| With no recording | "with no recording" `P/statistics/distributionWords.ts:170` | sem registro | sin registro | Why an activity is left out, as the seven rows after it. Follows Recording. |
| With no power recorded | "with no power recorded" `P/statistics/distributionWords.ts:172` | sem potência registrada | sin potencia registrada | **?** As With no pace recorded. "Registrada" agrees with "potência" / "potencia". |
| With no pace recorded | "with no pace recorded" `P/statistics/distributionWords.ts:174` | sem ritmo registrado | sin ritmo registrado |  |
| With no laps to read | "with no laps to read" `P/statistics/distributionWords.ts:176` | sem voltas para ler | sin vueltas que leer | Said of a swim, one in open water included. |
| With no heart rate | "with no heart rate" `P/statistics/distributionWords.ts:178` | sem frequência cardíaca | sin frecuencia cardíaca |  |
| With no threshold on that day | "with no threshold on that day" `P/statistics/distributionWords.ts:180` | sem limiar naquele dia | sin umbral ese día |  |
| Not worked out yet | "not worked out yet" `P/statistics/distributionWords.ts:182` | ainda sem cálculo | aún sin calcular | **?** The next syncs put it right. |
| With nothing to count | "with nothing to count" `P/statistics/distributionWords.ts:184` | sem nada a contar | sin nada que contar |  |
| Counted on a threshold of Intervals.icu | "Activities counted on a threshold of Intervals.icu, not your own" `P/statistics/distributionWords.ts:45` | Atividades contadas com um limiar do Intervals.icu, não com o seu | Actividades contadas con un umbral de Intervals.icu, no con el tuyo |  |
| In neither view | "in neither view" `P/statistics/distributionWords.ts:47` | em nenhuma das duas visões | en ninguna de las dos vistas | Of the other sports. |
| Short lines (across a bar) | "The short lines across a bar" `P/statistics/distributionWords.ts:55` | Os traços curtos sobre uma barra | Las líneas cortas sobre una barra | **?** Where the aim divides the bar. |
| Notes | "Notes" `P/statistics/distributionWords.ts:59` | Observações | Notas | The head of a column of sentences. |
| View (a way of counting) | "beside the view by power and pace" `B/words/catalogs/statistics.yaml:10` | Visão | Vista |  |
| The week's aim | "the plan and its aim" `B/words/catalogs/statistics.yaml:10` | O alvo da semana | El objetivo de la semana | The English says "its aim", the plan's. |
| Recovery signals | "Recovery signals" `P/statistics/recoveryWords.ts:11` | Sinais de recuperação | Señales de recuperación | The heading: HRV, resting heart rate and sleep over time. |
| Signal | "Signal" `P/statistics/recoveryWords.ts:13` | Sinal | Señal | Before the choice between the three. |
| HRV | "HRV" `P/statistics/recoveryWords.ts:14` | HRV | HRV | As in the sentences of readiness. |
| Sleep | "Sleep" `P/statistics/recoveryWords.ts:16` | Sono | Sueño |  |
| 3 months | "months" `P/statistics/recoveryWords.ts:17` | meses (um: mês) | meses (uno: mes) | A period, after its number. |
| Night shown | "Night shown" `P/statistics/recoveryWords.ts:19` | Noite mostrada | Noche mostrada | Follows Week shown. |
| Day shown | "Day shown" `P/statistics/fitnessWords.ts:12` | Dia mostrado | Día mostrado | Follows Week shown. |
| Back to the newest night | "Back to the newest night" `P/statistics/recoveryWords.ts:21` | Voltar à noite mais recente | Volver a la noche más reciente |  |
| Day | "Day" `P/statistics/recoveryWords.ts:22` | Dia | Día | The name of a figure and the head of a column. |
| 7-day average | "-day average" `P/statistics/recoveryWords.ts:23` | Média de 7 dias | Media de 7 días |  |
| Short under | "Short under" `P/statistics/recoveryWords.ts:26` | Sono curto abaixo de | Sueño corto por debajo de | **?** The name of a figure and of a line: a night under it is short. |
| Not recorded | "Not recorded" `P/statistics/recoveryWords.ts:27` | Sem registro | Sin registro | Of a night. Follows Recording. |
| No night has this signal | "No night in this period has this signal." `P/statistics/recoveryWords.ts:28` | Nenhuma noite deste período tem este sinal. | Ninguna noche de este periodo tiene esta señal. |  |
| The shaded area | "the shaded area is your usual range, from the" `P/statistics/recoveryWords.ts:30` | a área sombreada é a sua faixa habitual, com base nos 60 dias anteriores | el área sombreada es tu rango habitual, a partir de los 60 días anteriores | **?** The ending: what the range is worked out from. The number is the server's. |
| The upper line / the lower line | "the upper line is your average" `P/statistics/recoveryWords.ts:32` | a linha de cima / a linha de baixo | la línea de arriba / la línea de abajo | Sleep's two lines. |
| By night | "by night" `P/statistics/recoveryWords.ts:34` | por noite | por noche | The table's caption, after the signal's name. |
| Sleep below your usual (any night) | "Sleep more than 90 minutes below your usual." `B/words/catalogs/statistics.yaml:16` | Sono mais de 90 minutos abaixo do seu habitual. | Sueño más de 90 minutos por debajo de lo habitual en ti. | Readiness says "Last night's sleep" of last night alone. |
| Not enough nights for an average | "Not enough nights for an average: it needs 4 of the 7 that end with this one." `B/words/catalogs/statistics.yaml:19` | Não há noites suficientes para uma média: são necessárias 4 das 7 que terminam com esta. | No hay noches suficientes para una media: se necesitan 4 de las 7 que terminan con esta. | **?** The ending: this one is the night shown. |
| Heat and altitude (a section) | "Heat and altitude" `P/statistics/heatAltitudeWords.tsx:15` | Calor e altitude | Calor y altitud | The log of the sessions marked. A record: never "aclimatação" / "aclimatación". |
| Mark (the head of a column) | "Mark" `P/statistics/heatAltitudeWords.tsx:56` | Marca | Marca | What a session is marked and by what. |
| By your number (whose a mark is) | "Hot, by your number" `P/statistics/heatAltitudeWords.tsx:62` | No calor, pelo seu valor | Con calor, por tu valor | **?** Short, in a table. |
| Marked by you | "Hot, marked by you" `P/statistics/heatAltitudeWords.tsx:60` | No calor, marcado por você | Con calor, marcado por ti |  |
| The series (the daily loads, in a data check) | "days of the series" `P/statistics/dailyCheckWords.ts:21` | O histórico | El historial | As Series up to. |
| Start from nothing; need time to meet | "both sides start from nothing and need time to meet" `P/statistics/dailyCheckWords.ts:21` | Partem do zero; precisam de tempo para se aproximar | Parten de cero; necesitan tiempo para acercarse | Of our fitness and Intervals.icu's. "Coincidir" was the first choice in both, changed after the reading back. |
| The shaded band (a tolerance on a chart) | "The shaded band is the tolerance." `P/statistics/dailyCheckWords.ts:31` | A área sombreada | El área sombreada | As The shaded area. "Faixa" / "franja" weighed. |
| … from Intervals.icu (how far a day is from its number, for a screen reader) | "fitness …, fatigue … from Intervals.icu" `P/statistics/dailyCheckWords.ts:34` | diferença em relação ao Intervals.icu: condicionamento …, fadiga … | diferencia respecto a Intervals.icu: condición física …, fatiga … | Word for word it would read as Intervals.icu's own number. |
| Difference (from Intervals.icu's) | "Difference" `P/statistics/checksWords.ts:26` | Diferença | Diferencia | The head of a column: "Diferença de carga" / "Diferencia de carga". "Desvio" / "desviación" weighed. |
| It is counted, and nothing is asked of it | "it is counted, and nothing is asked of it" `P/statistics/ridesCheckWords.ts:15` | O resultado é contado, sem exigência de um mínimo | El resultado se cuenta, sin exigir un mínimo | Said so after the reading back. |
| Loads by itself (a part of the screen) | "so this part loads by itself" `P/statistics/ridesCheckWords.ts:41` | Carrega separadamente | Se carga por separado |  |
| Nothing to compare | "Nothing to compare" `P/statistics/ridesCheckWords.ts:48` | Nada para comparar | Nada que comparar | "Sem comparação" / "sin comparación" weighed. |
| Counts as no power (a flagged part, in our curve) | "Our curve counts that part as no power" `P/statistics/ridesCheckWords.ts:54` | Conta essa parte como se não houvesse potência | Cuenta esa parte como si no hubiera potencia | Said so after the reading back. The part "está sinalizada" / "está señalada", a state. |
| Pace curve | "Pace curve" `P/statistics/paceCurveWords.ts:11` | Curva de ritmo | Curva de ritmo | The heading. Follows Power curve. |
| Hill-corrected | "Hill-corrected" `P/statistics/paceCurveWords.ts:22` | Ajustado à inclinação | Ajustado a la pendiente | **?** Said of the pace. Follows Grade-adjusted pace. |
| As recorded | "As recorded" `P/statistics/paceCurveWords.ts:23` | Como registrado | Como se registró | The other form: the hills left in. |
| On the flat | "would have given on the flat" `P/statistics/paceCurveWords.ts:25` | no plano | en llano | **?** PT: "plano" is also a training plan, in the same section. |
| The hills left in | "with the hills left in" `P/statistics/paceCurveWords.ts:27` | sem corrigir as subidas e descidas | sin corregir las subidas y bajadas |  |
| Last 90 days | "Last 90 days" `P/statistics/paceCurveWords.ts:28` | Últimos 90 dias | Últimos 90 días | The name of a line, as the two after it. |
| The 90 days before | "The 90 days before" `P/statistics/paceCurveWords.ts:29` | 90 dias anteriores | 90 días anteriores |  |
| All time | "All time" `P/statistics/paceCurveWords.ts:30` | Todo o histórico | Todo el historial |  |
| No run this long | "No run this long" `P/statistics/paceCurveWords.ts:32` | Nenhuma tão longa | Ninguna tan larga | **?** Short, for a phone: the run is not named, and the feminine agrees with "corrida" / "sesión". |
| No ride this long | "No ride this long" `P/statistics/powerCurveWords.ts:20` | Nenhum tão longo | Ninguna tan larga | Short, as No run this long. For a screen reader the ride is named: "nenhum pedal tão longo" / "ninguna sesión en bici tan larga". |
| Duration shown | "Duration shown" `P/statistics/paceCurveWords.ts:34` | Duração mostrada | Duración mostrada | Follows Week shown. |
| Best pace | "Best pace" `P/statistics/paceCurveWords.ts:36` | Melhor ritmo | Mejor ritmo |  |
| Best power | "Best power" `P/statistics/powerCurveWords.ts:22` | Melhor potência | Mejor potencia | "Potência máxima" / "potencia máxima" weighed: it is another thing. |
| Set on (the day of a best) | "Set on" `P/statistics/paceCurveWords.ts:37` | Dia | Día | The head of a column of days. |
| Critical speed | "critical speed" `P/statistics/paceCurveWords.ts:45` | velocidade crítica | velocidad crítica | Said as a pace. |
| Critical velocity | "critical velocity 3 to 6% faster than the steady state" `B/words/catalogs/sources.yaml:172` | velocidade crítica | velocidad crítica | A paper's word for Critical speed. |
| With 172 m above it | "with 172 m above it" `P/statistics/paceCurveWords.ts:45` | acima dela | por encima de ella | **?** The distance above critical speed. The number is the server's. |
| A reading of your best efforts | "a reading of your best efforts" `P/statistics/paceCurveWords.ts:47` | uma leitura dos seus melhores esforços | una lectura de tus mejores esfuerzos | **?** Not a threshold. The same of critical power, in `P/statistics/powerCurveWords.ts`. |
| Work above it | "of work above it" `P/statistics/powerCurveWords.ts:12` | trabalho acima dela | trabajo por encima de ella | **?** The work above critical power, in kilojoules. |
| Fitted curve | "Fitted curve" `P/statistics/fittedCurveWords.ts:6` | Curva ajustada | Curva ajustada | **?** The curve fitted to the best efforts, in both sections. |
| Outside the fit | "Outside the fit" `P/statistics/fittedCurveWords.ts:8` | Fora do ajuste | Fuera del ajuste | **?** At a length of time the fitted curve does not reach. |
| The thin line with dots | "The thin line with dots" `P/statistics/fittedCurveWords.ts:10` | A linha fina com pontos | La línea fina con puntos | How the chart draws it. |
| No critical power to show | "Your rides with power of the last 90 days do not reach 3 of the durations" `B/words/catalogs/statistics.yaml:5` | Seus pedais com potência dos últimos 90 dias não cobrem 3 das durações entre 3 e 15 minutos, sendo uma de 5 minutos ou menos e outra de 12 minutos ou mais, por isso não há potência crítica para mostrar | Tus sesiones en bici con potencia de los últimos 90 días no cubren 3 de las duraciones entre 3 y 15 minutos, una de ellas de 5 minutos o menos y otra de 12 minutos o más, por eso no hay ninguna potencia crítica que mostrar | The whole sentence. The screen adds its full stop. |

## 3. The methodology and template names

All 39: four methodologies, 32 templates and three tests. Where a name stands in several files,
the first is given. A template's name becomes a session's title on the Calendar and on the
watch, so each is short and says the kind of work first.

| English | Where the app says it | Portuguese (Brazil) | Spanish | Note |
|---|---|---|---|---|
| Polarized 80/20 | "Polarized 80/20" `B/methodology/files/polarized_80_20.yaml:16` | Polarizado 80/20 | Polarizado 80/20 | Agrees with "método" / "treino". |
| Pyramidal | "Pyramidal" `B/methodology/files/pyramidal.yaml:19` | Piramidal | Piramidal |  |
| Norwegian | "Norwegian" `B/methodology/files/norwegian.yaml:29` | Norueguês | Noruego | "Método norueguês" / "método noruego" in a sentence. |
| Long distance | "Long distance" `B/methodology/files/long_distance.yaml:35` | Longa distância | Larga distancia |  |
| Short intervals | "Short intervals" `B/methodology/files/polarized_80_20.yaml:172` | Intervalos curtos | Intervalos cortos | Bike. |
| Long intervals | "Long intervals" `B/methodology/files/polarized_80_20.yaml:198` | Intervalos longos | Intervalos largos | Bike. |
| Short run intervals | "Short run intervals" `B/methodology/files/polarized_80_20.yaml:222` | Intervalos curtos, corrida | Intervalos cortos, carrera | The sport goes last: the watch shows it anyway if the title is cut. |
| Long run intervals | "Long run intervals" `B/methodology/files/polarized_80_20.yaml:246` | Intervalos longos, corrida | Intervalos largos, carrera | Long intervals of running, not intervals in a long run. |
| Short swim intervals | "Short swim intervals" `B/methodology/files/polarized_80_20.yaml:271` | Intervalos curtos, natação | Intervalos cortos, natación |  |
| Long swim intervals | "Long swim intervals" `B/methodology/files/polarized_80_20.yaml:296` | Intervalos longos, natação | Intervalos largos, natación |  |
| Threshold intervals | "Threshold intervals" `B/methodology/files/pyramidal.yaml:215` | Intervalos de limiar | Intervalos de umbral | Bike. |
| VO2max intervals | "VO2max intervals" `B/methodology/files/pyramidal.yaml:239` | Intervalos de VO2max | Intervalos de VO2max | Bike. "VO2max" kept without an accent, as watches write it. |
| VO2max run intervals | "VO2max run intervals" `B/methodology/files/pyramidal.yaml:265` | Intervalos de VO2max, corrida | Intervalos de VO2max, carrera |  |
| VO2max swim intervals | "VO2max swim intervals" `B/methodology/files/pyramidal.yaml:352` | Intervalos de VO2max, natação | Intervalos de VO2max, natación |  |
| Tempo intervals | "Tempo intervals" `B/methodology/files/pyramidal.yaml:290` | Intervalos em ritmo tempo run | Intervalos a ritmo tempo | **?** Run. PT: "intervalos de tempo" would read as intervals of time. "Intervalos de ritmo" is shorter and vaguer. |
| CSS hundreds | "CSS hundreds" `B/methodology/files/pyramidal.yaml:323` | Tiros de cem metros em CSS | Series de cien metros a CSS | **?** Swim. Without "100 m", since a translation has no digits that its English lacks. "Cem metros em ritmo de CSS" / "Cien metros a ritmo de CSS" weighed (section 4). |
| Threshold 8-minute repeats | "Threshold 8-minute repeats" `B/methodology/files/norwegian.yaml:273` | Limiar, tiros de 8 min | Umbral, series de 8 min | Bike. "Limiar" goes first, so a cut title still says what it is. |
| Threshold 12-minute repeats | "Threshold 12-minute repeats" `B/methodology/files/norwegian.yaml:303` | Limiar, tiros de 12 min | Umbral, series de 12 min | Bike. |
| Threshold 6-minute run repeats | "Threshold 6-minute run repeats" `B/methodology/files/norwegian.yaml:386` | Limiar, tiros de 6 min, corrida | Umbral, series de 6 min, carrera |  |
| Threshold 3-minute run repeats | "Threshold 3-minute run repeats" `B/methodology/files/norwegian.yaml:420` | Limiar, tiros de 3 min, corrida | Umbral, series de 3 min, carrera |  |
| Threshold 100 m swim repeats | "Threshold 100 m swim repeats" `B/methodology/files/norwegian.yaml:456` | Limiar, tiros de 100 m, natação | Umbral, series de 100 m, natación |  |
| Threshold 200 m swim repeats | "Threshold 200 m swim repeats" `B/methodology/files/norwegian.yaml:512` | Limiar, tiros de 200 m, natação | Umbral, series de 200 m, natación |  |
| Endurance ride indoors | "Endurance ride indoors" `B/methodology/files/polarized_80_20.yaml:322` | Pedal de endurance no rolo | Resistencia en bici en rodillo | **?** PT: "endurance" is what cyclists say; "resistência" and "Z2" too. ES: "fondo" is also said, and suggests a long ride; these start at 45 min; the bike is named, since "resistencia en rodillo" can be read as the trainer's resistance. |
| Endurance ride outdoors | "Endurance ride outdoors" `B/methodology/files/polarized_80_20.yaml:330` | Pedal de endurance ao ar livre | Resistencia en bici al aire libre | PT: "na rua" is shorter and more spoken. |
| Endurance run outdoors | "Endurance run outdoors" `B/methodology/files/polarized_80_20.yaml:338` | Rodagem ao ar livre | Rodaje al aire libre | **?** PT: "corrida leve" is plainer; "rodagem" is the coach's word. ES: "trote" in the south of Latin America. |
| Endurance run on the treadmill | "Endurance run on the treadmill" `B/methodology/files/polarized_80_20.yaml:346` | Rodagem na esteira | Rodaje en cinta |  |
| Endurance swim in the pool | "Endurance swim in the pool" `B/methodology/files/polarized_80_20.yaml:354` | Natação de endurance na piscina | Natación de resistencia en piscina | ES: the swim is named. |
| Endurance swim in open water | "Endurance swim in open water" `B/methodology/files/polarized_80_20.yaml:362` | Natação de endurance em águas abertas | Natación de resistencia en aguas abiertas | ES: the swim is named. PT is long for a watch; "Endurance em águas abertas" would do. |
| Long ride with a late race block | "Long ride with a late race block" `B/methodology/files/long_distance.yaml:757` | Pedal longo, bloco final de prova | Salida larga en bici, bloque final de competición | PT: see section 4. ES: the bike is named, since nothing else in the title names it. |
| Long ride with a late Ironman block | "Long ride with a late Ironman block" `B/methodology/files/long_distance.yaml:918` | Pedal longo, bloco final de Ironman | Salida larga en bici, bloque final de Ironman | ES: as the row above. |
| Long run with a late race block | "Long run with a late race block" `B/methodology/files/long_distance.yaml:881` | Corrida longa, bloco final de prova | Rodaje largo, bloque final de competición | Follows Long run. |
| Long run with a late Ironman block | "Long run with a late Ironman block" `B/methodology/files/long_distance.yaml:1049` | Corrida longa, bloco final de Ironman | Rodaje largo, bloque final de Ironman | Follows Long run. |
| Half distance race-pace ride | "Half distance race-pace ride" `B/methodology/files/long_distance.yaml:849` | Pedal em ritmo de meia distância | Bici a ritmo de media distancia | "Race" is left out to keep the title short: the pace of a distance is its race pace. |
| Half distance race-pace run | "Half distance race-pace run" `B/methodology/files/long_distance.yaml:786` | Corrida em ritmo de meia distância | Carrera a ritmo de triatlón de media distancia | **?** PT: could be taken for a half marathon's pace (section 4). ES: "triatlón" is said, since in running "media distancia" is also the 800 to 1500 m. |
| Half distance race-pace swim | "Half distance race-pace swim" `B/methodology/files/long_distance.yaml:817` | Natação em ritmo de meia distância | Natación a ritmo de media distancia |  |
| Full distance race-pace swim | "Full distance race-pace swim" `B/methodology/files/long_distance.yaml:983` | Natação em ritmo de distância completa | Natación a ritmo de distancia completa |  |
| FTP test, 20 minutes | "FTP test, 20 minutes" `B/methodology/tests/threshold_tests.yaml:76` | Teste de FTP, 20 min | Test de FTP, 20 min |  |
| Run threshold test, 30 minutes | "Run threshold test, 30 minutes" `B/methodology/tests/threshold_tests.yaml:111` | Teste de limiar na corrida, 30 min | Test de umbral en carrera, 30 min |  |
| CSS test, 400 m and 200 m | "CSS test, 400 m and 200 m" `B/methodology/tests/threshold_tests.yaml:132` | Teste de CSS, 400 m e 200 m | Test de CSS, 400 m y 200 m |  |

## 4. Open questions

These were put to the athlete with the draft and were not answered one by one: for each, the
draft's own choice, the one in the tables above, stands.

1. The coach: "Treinador" / "Entrenador", or "Coach" in every language, as in the app's name?
2. "Ritmo" or "pace" in Portuguese, for the run?
3. "Corrida longa" or "longão"? And "pedal", or "bike", for a ride?
4. Interval repeats in Portuguese: "tiros" also for threshold work, or "repetições"? The blind
   reader of step 9 of the languages answered against "tiros" for repeats of eight to twenty minutes
   on the bike and for 800 m in the pool, and would say "blocos", which is the word of Block here;
   "repetições" clashes with nothing. It is put to the athlete again with that step.
5. "Brick" kept, or "treino de transição"?
6. Fitness: "Condicionamento", or "Fitness" as many apps leave it? And "Rampa" for Ramp?
7. The week's brief: "orientações da semana", "briefing da semana", or another word?
8. "Prontidão" for Readiness, and "Objetivo de limiar" for a marker goal: do they say it?
9. Taper in Spanish: "afinamiento", "puesta a punto" or "taper"? A Spanish-speaking athlete should decide.
10. Titles on the watch: is the sport at the end ("Intervalos curtos, corrida") right, or not needed at all?

Step 3 of the languages, the Calendar and its pages, added these. The first four are answered:
the athlete read the Portuguese on 2026-12-23, these words marked, and accepted it as written.
The others are open, and for each the wording in the catalogs stands until one is changed.

11. Portuguese, answered: "O que os pedais mostram" is kept for the section What the rides show.
    "Pedais" is first the bike's pedals, and "pedaladas" was weighed. Settings' own
    heading, "What your rides show", says the same words since step 7, which puts the word to
    the athlete again beside a figure in watts (question 50).
12. Portuguese, answered: "contrarrelógio", a cycling word, is kept for a run's time trial.
13. Portuguese, answered: "Triathlon", and not "triatlo", is kept as the name of the discipline.
14. Portuguese, answered: "Calculadas aqui" (which loads), "Do início ao fim" (a time) and "A
    partir de" (the name of a figure) are kept, as short as their English.
15. Spanish: "carrera" is the run and a race. It is kept as the sport's name, with "carrera a
    pie" where the run owns a number. Is that enough?
16. Spanish: "prueba" is the race and also a test. And "Disposición" for Readiness?
17. Spanish: "Bici" as the name of a ride? "Bici de montaña" is also the object.
18. Spanish: "Rodaje largo" for the long run is Spain's word: is it understood elsewhere?
19. Spanish: the date inside a sentence is short ("el 24 nov 2026"), as the formatter gives it.
    Does it read well?
20. Both: "Não feito" / "No hecha" for Missed and "Marcar como visto" for Acknowledge say a
    little less than the English. Is there a better word?

Step 4 of the languages, the week on Planning, added these. The first two, and the Portuguese
of the three after them, are answered: the athlete read the Portuguese on 2026-12-23, these
words marked, and accepted it as written. The Spanish ones are open, and for each the wording
in the catalogs stands until one is changed.

21. Portuguese, answered: "Feito a partir de" is kept as the name of the section Made from. A
    blind reader found it cut off as a heading, and "Em que o plano se baseia" was weighed.
22. Portuguese, answered: "A corrida" is kept as the run of a race day. It can be read as the
    race itself, and beside the swim and the bike it is clear.
23. Portuguese, answered: "editado fora" is kept. Spanish, open: "editada fuera". Neither says
    outside what, as the English does not. It is the word of the Calendar too.
24. Portuguese, answered: "Uma semana não pode receber essas orientações" is kept. Spanish,
    open: "Una semana no puede recibir esas indicaciones". Both are faithful and hard to act
    on, as the English is.
25. Portuguese, answered: "não há plano sem atleta", said before the first import, is kept.
    Spanish, open: "no hay plan sin atleta". Both are strange to the athlete who reads them, as
    the English is.
26. Spanish: "carrera suave" for easy running, where "carrera" is also a race. "Carrera a pie
    suave" was weighed, and "la carrera a pie" is used where the run stands alone.
27. Spanish: "aumentar la condición física". The model that compared the reading back with the
    English would say "mejorar"; "aumentar" is kept because fitness here is a number.
28. Spanish: "Salida larga" as the name of the long ride, beside "Rodaje largo" for the run.
29. Spanish: "competición" beside "prueba", in "sesión específica de competición".
30. Spanish: "Hecho el" as the name of a row, for the day a plan was made. And "afinamiento" for
    the taper is now on Planning too (question 9).

The first rows under Statistics were written by the builders of Volume and Sessions done as
planned (spec 4.3) on 2026-12-23, and the athlete has not read them yet. The Spanish has no reader, as
everywhere (R443). The three marked **?** there are the first to look at: "Percentual" /
"Porcentaje" for Share, "avaliado" / "evaluada" for a session judged, and "classe" / "clase" for
its class.

The 29 rows of Intensity, under Statistics too, were written by the builders of that section and of
its route on 2026-12-28 (spec 4.3), and the athlete has not read them yet. The Spanish has no
reader. The 7 marked **?** are the first to look at: "bike por potência" / "bici por potencia" for
rides by power, "por voltas" / "por vueltas" for pool swims, "Não contado desta forma" / "No contado
de esta forma", the sentence of too little time counted, "sem potência registrada" / "sin potencia
registrada", "ainda sem cálculo" / "aún sin calcular", and "traços curtos" / "líneas cortas" for the
lines of the aim.

The 17 rows of Recovery signals, under Statistics too, were written by the builders of that section
and of its route on 2026-12-28 (spec 4.3), and the athlete has not read them yet. The Spanish has no
reader. The 3 marked **?** are the first to look at: "Sono curto abaixo de" / "Sueño corto por debajo
de" for Short under; the endings "com base nos 60 dias anteriores" / "a partir de los 60 días
anteriores"; and "que terminam com esta" / "que terminan con esta".

The rows of the pace curve, critical power and the fitted curve, the last under Statistics, were
written by the builders of those sections and of their routes on 2026-12-29 (spec 4.3), and the
athlete has not read them yet. The Spanish has no reader. The ones marked **?** are the first to look
at, and "no plano" before the others: the same section says "plano" of a training plan.

Step 5 of the languages, the rules a week breaks, added these. All are open: the athlete had not
read the step's Portuguese when it was pushed, and for each the wording in the catalogs stands
until one is changed.

31. Portuguese: "O que impede:" for "In the way:", before the rules that no week could keep. "No
    caminho:" was read as "on the way", and "Regras que impedem:" was weighed and is wrong with
    one rule.
32. Portuguese: "dele" for "its" ("o modelo dele", "o esporte dele"). It is heavy, and a blind
    reader asked whose; "seu" would read as yours.
33. Portuguese: "na ordem da prova" for race order, the order of a brick's legs.
34. Both: "os limiares guardados com o treino" / "los umbrales guardados con la sesión" for a
    session's snapshot, and "limiar de referência" / "umbral de referencia" for a step's anchor.
35. Both: "os dias antes da prova" / "los días antes de la prueba" can be read as every day before
    the race, as open as the English is.
36. Spanish: "rodaje largo" beside "carrera" (question 18); "sesiones clave de carrera", which can be
    read as race sessions; and "Lo que lo impide:" for "In the way:".

Step 6 of the languages, the rest of Planning, added these. All are open: the athlete had not read
the step's Portuguese when it was pushed, and for each the wording in the catalogs stands until one
is changed.

37. Portuguese: "A prontidão está vermelha". A blind reader expected "no vermelho", which is also
    said of a bank account.
38. Both: "Alteração redigida pelo treinador." / "Cambio redactado por el entrenador." for "Drafted
    by the coach."
39. Both: "Refazer" / "Rehacer" for Make again. It is also the usual word for redo, and stands beside
    "Desfazer" / "Deshacer".
40. Both: a date inside a sentence, as the formatter gives it. Portuguese writes "1 de dez.", where
    Brazil expects "1º de dez."; Spanish writes "martes, 1 dic", with a comma; and a range of days
    puts a dash after "de" / "del" (see also question 19).
41. Both: "janela" / "franja" stand short on the editor, where the row Window asks for the long form
    at its first use on a screen.
42. Spanish: "La disposición está en rojo". "Disposición" alone was first read as arrangement or
    willingness, and the row Readiness asks for "disposición para entrenar" at first use, which
    stands in no line of this step.
43. Both, of what a change does to a session: "permanece na própria semana" / "permanece en su propia
    semana" (stays in its own week), "inclui um dia que já passou" / "incluye un día que ya pasó"
    (reaches a day that has passed), "no máximo um dia" / "un día como máximo" (within one day), and
    in Portuguese "definida pelo nível dele" (follows its level).
44. Both, of what was found in a week: "em torno do que você mantém" / "en torno a lo que conservas"
    (around what you keep) and "já foi feito" / "ya se hizo" (already trained).
45. Spanish: "se recupera la sesión", which says "la sesión" twice in one sentence, as the row Made
    up asks; "no se puede mover ni convertir en"; "admite esta sesión clave" (can take); and "la
    semana que hay que evaluar" (the week to judge).
46. Both, of the report: "para compensar" (to catch up), "calculada normalmente" / "se calcula con
    normalidad" (worked out as usual), "indicada pela segunda-feira dela" / "se indica por su lunes"
    (named by its Monday), "a semana seguinte" / "la semana siguiente" (the week after it), "não
    planejadas" / "no planificadas" (not planned) and "de 1 h no plano" / "de 1 h en el plan" (of
    1 h planned). Portuguese: "até haver treinos suficientes que contem" (until enough sessions
    count).
47. Both, of the editor: "Ações do treino" / "Acciones de la sesión" (Actions for), "Escolha um dia" /
    "Elige un día" (Choose a day), "a duração deste" / "la duración de esta" (this one's length),
    "antes que seja aplicada" / "antes de que se aplique" (before it is applied), "permanecem" /
    "permanecen" (stay), "Alteração aplicada." / "Cambio aplicado." (Changed.), "Trocar com outro
    treino" / "Intercambiar con otra sesión" as the name of the form of Swap with…, "06:00 a 07:15"
    for a window, "O que esta alteração muda" / "Lo que modifica este cambio" (What this changes) and
    "Nenhum tempo planejado." / "Ningún tiempo planificado." (No planned time.).
48. Both, of the history: "substituída depois" / "reemplazada después" (replaced since), "Reversão da
    alteração de" / "Reversión del cambio del" (Reverted the change of), "Não existia" / "No existía"
    (Not there) and "Semana refeita" / "Semana rehecha" (Made again).

Step 7 of the languages, the first half of Settings, added these. All are open: the athlete had not
read the step's Portuguese when it was pushed, and for each the wording in the catalogs stands until
one is changed. The first three are put to the athlete with it; the first was accepted before.

49. Portuguese: zero in the singular, "0 dia", "0 atividade nova", or in the plural, "0 dias"? It is
    the plural rule of every step, and the athlete accepted it on 2026-12-23 ("0 evento removido").
    It is asked again only because Settings shows it often; no answer means it stays.
50. Portuguese: "pedal" and "pedais" for a ride, beside a figure in watts. "O que os pedais mostram"
    was first read as the bike's pedals (see also question 11).
51. Portuguese: "Destinos" as the name of the section on where the workouts are sent.
52. Spanish: "período", in Settings and in the server's sentence on missing activities, or "periodo",
    as Statistics has it? Both are right, and the two should be one.
53. Spanish: the decimal comma for a reader who types a point, as in Mexico and Central America.
54. Both: "analisadas" / "analizadas" for the runs and swims the application read. The English says
    "read".
55. Both: the name of a ride inside a sentence, "no pedal {name}" / "en la sesión en bici {name}",
    where the English says "in {name}".

Step 8 of the languages, the second half of Settings, added these. All are open: the athlete had not
read the step's Portuguese when it was pushed, and for each the wording in the catalogs stands until
one is changed. The first two are put to the athlete with it.

56. Both: should the load of a week's brief, on Planning, take a comma? It is a number field, whose
    mark is the browser's; it would become a text field.
57. Portuguese: "Pedais leves" as the name of a figure, or "Treinos leves de bike"? (See also
    question 50.)
58. Spanish: "Carrera" or "Carrera a pie" as the sport's name standing alone, as in the list of
    earlier goals? (See also question 15.)
59. Both: "Dias diferentes da semana habitual" / "Días distintos de la semana habitual" for "Days that
    differ", and "um dia específico" / "un día concreto" for a single day.
60. Both: "Sem disponibilidade" / "Sin disponibilidad" for "Not available".
61. Both: "Retomar" for "Take back", of a goal set aside, and "deixado de lado" / "dejado de lado" for
    "set aside".
62. Both: "Mensagens hoje" / "Mensajes hoy" for "Turns today".
63. Spanish: "1.000 km" or "1000 km", in the refusals of a distance.

Step 9 of the languages, the methodologies, added these, and gave question 4 a reader's answer. All
are open: the athlete had not read the step's Portuguese when it was written, and for each the wording
in the catalogs stands until one is changed. Question 4 and the first three are put to the athlete
first.

64. Portuguese: "Intervalos em ritmo tempo run", or "em ritmo de tempo run"?
65. Portuguese: "Corrida em ritmo de meia distância": can a runner take it for the half marathon's
    pace? The other wording is "Corrida em ritmo de triathlon de meia distância".
66. Portuguese: "Pedal longo, bloco final de prova" and "Corrida longa, bloco final de prova": are they
    read as the last block of a race? The other wording is "bloco em esforço de prova no fim".
67. Portuguese: "Treinos simples de limiar" for single threshold sessions: is it read as uncomplicated
    sessions? "Único" was weighed and rejected (see the row Single session).
68. Portuguese: "com um descanso curto e leve entre eles", of three swim sessions. The rest is swum
    easy, not stopped; "com um descanso curto, nadando leve, entre eles" says so, and says more than
    the English.
69. Portuguese: "Tiros de cem metros em CSS" as a name, or "Cem metros em ritmo de CSS"?
70. Portuguese: "Rodagem ao ar livre" and "Rodagem na esteira" as names, where their descriptions say
    "corrida leve"?
71. Portuguese: "Sustenta:" before what a source backs, or "Embasa:"?

Step 9b of the languages, what a methodology's sources back, added these. All are open: the athlete
had not read the step's Portuguese when it was written, and for each the wording in the catalogs
stands until one is changed. The first three are put to the athlete first.

72. Portuguese: "tiros" for efforts of 8 to 12 minutes, in these notes too? It is question 4 again.
73. Portuguese: "dia de limiar duplo" and "treino de limiar duplo", where the English of these notes
    says only "double day" and "double session"? The name of step 9 was kept.
74. Portuguese: "base de" and "base para" for "behind", of a source that is the ground for a number?
75. Portuguese: "cálculo de quem leu o estudo" for "the reader's arithmetic", beside "cálculo nosso"
    for "our arithmetic"?
76. Portuguese: "limiar de referência" for a swim target's anchor? (See also question 34.)
77. Portuguese: "a direção de" (the direction of), "dias pesados" (heavy days) beside "dias fortes",
    "atletas de categorias por idade" (age groupers) and "estado estável" (steady state)?
78. Portuguese: "o FTP fica em torno da potência" for "FTP is about the power"?
79. Not of the Portuguese: twelve of the English notes are unclear in themselves (R708). They change
    only with a new version of their file. Is that wanted some day?

Step 10 of the languages, Statistics and the charts, added these. All are open: the athlete had not
read the step's Portuguese when it was written, and for each the wording in the catalogs stands
until one is changed. The first three are put to the athlete first.

80. Portuguese: "Conferências dos dados" for the data checks? The blind reader first thought of a talk.
81. Portuguese: "Cumpre" and "Não cumpre", for whether a data check is met: do they say enough alone?
82. Portuguese: "Rampa" for Ramp? It is the end of question 6 again.
83. Portuguese: "Nosso valor" at the head of a column, beside "Intervals.icu": is "our" clearly the
    application's?
84. Portuguese: "treino de natação" beside "corrida", as in "Corridas" and "Treinos de natação" for two
    groups?
85. Portuguese: "condizer com" for a number that agrees with Intervals.icu's?

Step 11 of the languages, the coach's panel, added these. All are open: the athlete had not read the
step's Portuguese when it was written, and for each the wording in the catalogs stands until one is
changed. The first four are put to the athlete first.

86. Portuguese: "classe" of a session, where the list of what is sent names it, or "resultado"?
87. Portuguese: "sua situação atual" for where you stand?
88. Portuguese: "A semana resultante" for the week a draft makes, or "Como a semana fica"?
89. Portuguese: "ponderação da frequência cardíaca" for heart-rate weighting: is it understood?
90. Portuguese: "A alteração proposta pelo treinador" for the coach's change?
91. Portuguese: "avaliou o esforço em 9 ou 10", or "com 9 ou 10"? It would change wherever the
    application says it.
92. Portuguese: "prova em vigor" for an event in force, or "prova ativa", or "prova cadastrada"?
93. Portuguese: "rampa" in the list of what is sent? It is question 82 again.
94. Portuguese: "Treinos que saem da semana:" for what a draft takes away, or "Treinos removidos:"?
95. Portuguese: "não está mais disponível" for an attached workout that is no longer there?

Step 14 of the languages, the choice of a language, added these. All are open: the athlete had not
read the step's Portuguese when it was written, and for each the wording in the catalogs stands until
one is changed.

96. Portuguese: "Idioma" for Language, or "Língua"?
97. Portuguese: "dispositivos" for devices, or "aparelhos"?
98. Portuguese: "a página recomeça nesse idioma", for the page that starts again once a language is
    saved?
