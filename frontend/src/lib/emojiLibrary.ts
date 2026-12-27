/** Emoji for words: one line per emoji, "emoji | German words | English words".
 * Only words whose emoji shows exactly what they mean; a vague match teaches
 * the wrong picture. Words with two meanings go into SENSES below.
 * German is matched with its capitals ("arm" is not "Arm"), English without. */
export const LIBRARY = `
👨 | Mann | man
👩 | Frau | woman
👶 | Baby | baby
🧒 | Kind | child, kid
👦 | Junge, Sohn | boy, son
👧 | Mädchen, Tochter | girl, daughter
👴 | Großvater, Opa | grandfather, grandpa
👵 | Großmutter, Oma | grandmother, grandma
👪 | Familie | family
👫 | Paar, Ehepaar | couple
👭 | Schwestern |
👬 | Brüder |
👥 | Leute, Gruppe, Menschen | people, group
👯 | Zwillinge, Zwilling | twins, twin
👰 | Braut | bride
🤵 | Bräutigam | groom, bridegroom
💒 | Hochzeit, heiraten | wedding, get married
💍 | Ehering, Verlobung | engagement, wedding ring
👨‍⚕️ | Arzt, Doktor | doctor, physician
👩‍⚕️ | Ärztin, Krankenschwester, Krankenpflegerin | nurse
👨‍🏫 | Lehrer | teacher
👩‍🏫 | Lehrerin |
🧑‍🎓 | Student, Studentin, Studierende | student
👨‍🍳 | Koch | chef
👩‍🍳 | Köchin |
👮 | Polizist, Polizistin, Polizei | police, policeman, police officer
👨‍🚒 | Feuerwehrmann | firefighter, fireman
🧑‍🌾 | Bauer, Bäuerin, Landwirt | farmer
🧑‍🔧 | Mechaniker, Mechanikerin, Automechaniker | mechanic
👷 | Bauarbeiter, Handwerker | builder, construction worker
🧑‍🎨 | Maler, Malerin, Künstler, Künstlerin | artist, painter
🧑‍✈️ | Pilot, Pilotin | pilot
🧑‍🚀 | Astronaut, Astronautin | astronaut
🧑‍⚖️ | Richter, Richterin | judge
🧑‍🔬 | Wissenschaftler, Wissenschaftlerin | scientist
🧑‍💻 | Programmierer, Programmiererin, Informatiker | programmer
🧑‍💼 | Geschäftsmann, Geschäftsfrau, Büroangestellte | businessman, businesswoman
🕵️ | Detektiv, Detektivin | detective
💇 | Friseur, Friseurin, Haarschnitt | hairdresser, haircut
🤴 | Prinz | prince
👸 | Prinzessin | princess
👑 | König, Königin, Krone | king, queen, crown
👼 | Engel | angel
🎅 | Weihnachtsmann | Santa Claus
👻 | Geist, Gespenst | ghost
🤖 | Roboter | robot
👽 | Außerirdischer, Alien | alien
🧙 | Zauberer, Hexe | wizard, witch
🤡 | Clown | clown
🦷 | Zahn, Zähne | tooth, teeth
👁️ | Auge, sehen | eye, see
👀 | Augen, schauen, gucken | eyes, look
👂 | Ohr, Ohren, hören | ear, ears, hear, listen
👃 | Nase, riechen | nose, smell
👄 | Mund | mouth
💋 | Kuss, küssen, Lippenstift | kiss
👅 | Zunge | tongue
🧠 | Gehirn, Hirn | brain
❤️ | Herz, Liebe, lieben | heart, love
🫁 | Lunge | lung, lungs
🦴 | Knochen | bone
💀 | Schädel, Totenkopf | skull
🩸 | Blut, Blutung, bluten | blood, bleed
💪 | stark, Muskel, Muskeln, Kraft | strong, muscle, strength
💪 | Arm | arm
🦵 | Bein, Knie | leg, knee
🦶 | Fuß | foot
🦶 | Füße, Zeh | feet, toe
✋ | Hand | hand
🙌 | Hände | hands
👆 | Finger, Zeigefinger | finger
💅 | Nagellack | nail polish
👍 | gut, Daumen | good, thumb
👎 | schlecht | bad
👌 | okay, in Ordnung | okay, OK
👏 | klatschen, Applaus, Beifall | clap, applause
👋 | hallo, Hallo, winken, tschüss, Tschüss, auf Wiedersehen, Auf Wiedersehen | hello, goodbye, bye
🙏 | bitten, beten, danke, Danke, Gebet | pray, thank you, thanks, please, prayer
🤝 | Vertrag, Vereinbarung | deal, agreement
🧔 | Bart | beard
😊 | glücklich, froh, zufrieden, lächeln, freundlich, Lächeln | happy, glad, smile, friendly
😂 | lachen, lustig | laugh, funny
😄 | fröhlich, Freude, sich freuen | cheerful, joy
😢 | traurig, Trauer, Träne | sad, sadness, tear
😭 | weinen | cry
😠 | böse, wütend, ärgerlich, Wut, sich ärgern | angry, anger
😱 | Angst, erschrecken, Schreck, schreien | fear, scream, scared
😨 | ängstlich, Panik | afraid, panic
😴 | schlafen, Schlaf, müde | sleep, asleep
🥱 | langweilig, gähnen, Langeweile, sich langweilen | boring, bored, yawn
😲 | überrascht, überraschend, erstaunt | surprised, surprising
😍 | verliebt, sich verlieben | in love
😳 | peinlich, schüchtern | embarrassed, shy
🤔 | denken, überlegen, nachdenken, Gedanke | think, thought
😕 | verwirrt | confused
😟 | besorgt, Sorge, sich Sorgen machen | worried, worry
😤 | frustriert | frustrated
😌 | entspannt, ruhig, sich entspannen | relaxed, calm, relax
😎 | cool | cool
🤓 | Streber | nerd
🤒 | krank, Fieber, Krankheit | sick, ill, fever, illness
🤧 | Schnupfen, Erkältung, niesen, erkältet | sneeze
🤕 | verletzt, Kopfschmerzen, Verletzung, Kopfschmerz | injured, headache, injury
🤢 | übel, Übelkeit, eklig | nauseous, disgusting
🤮 | sich übergeben, erbrechen | vomit, throw up
😷 | Mundschutz | face mask
🤫 | leise, Ruhe, schweigen, still | quiet, silence, silent
🤥 | lügen, Lüge, Lügner | liar
🤗 | umarmen, Umarmung | hug
🥵 | schwitzen | sweat
🥶 | frieren | freeze, freezing
🤯 | unglaublich | unbelievable
🤑 | reich, geldgierig | rich
🗣️ | sprechen, reden, sagen | speak, talk, say
💬 | Gespräch, Nachricht, sich unterhalten | conversation, message, chat
🤷 | keine Ahnung | no idea
🙋 | sich melden |
🏃 | laufen, rennen, joggen, Läuferin | run
🚶 | gehen, zu Fuß gehen, spazieren gehen, Fußgänger, Spaziergang | walk, pedestrian
🧍 | stehen | stand
🧎 | knien | kneel
💃 | tanzen, Tanz, Tänzerin | dance, dancer
🕺 | Tänzer |
🏊 | schwimmen, Schwimmer, Schwimmbad | swim, swimming, swimmer
🚴 | Rad fahren, Fahrrad fahren, Radfahrer | cycle, cycling, cyclist
🧗 | klettern | climb, climbing
🏋️ | Fitnessstudio, Gewichtheben | gym, weightlifting
🧘 | Yoga, meditieren, Meditation | yoga, meditate, meditation
⛷️ | Ski fahren, Skifahrer | ski, skiing
🏂 | Snowboard | snowboard
⛸️ | Schlittschuh, Schlittschuhe | ice skate
🏄 | surfen | surf, surfing
🚣 | rudern | row a boat
🎣 | angeln, Angel, fischen | fishing
🏇 | reiten | horse riding
🛀 | baden, Badewanne | bath, bathtub, take a bath
🚿 | Dusche, duschen, sich duschen | shower, take a shower
🪥 | Zahnbürste, Zähne putzen | toothbrush, brush your teeth
🧼 | Seife | soap
🧴 | Shampoo, Creme, Sonnencreme | shampoo, lotion, sunscreen
🧻 | Toilettenpapier, Klopapier | toilet paper
🚽 | Toilette, WC, Klo | toilet
🪒 | Rasierer, sich rasieren, rasieren | razor, shave
💄 | Schminke, sich schminken | lipstick
🐶 | Hund | dog
🐱 | Katze | cat
🐭 |  | mouse
🐹 | Hamster | hamster
🐰 | Kaninchen, Hase | rabbit, bunny
🦊 | Fuchs | fox
🐻 | Bär |
🐼 | Panda | panda
🐨 | Koala | koala
🐯 | Tiger | tiger
🦁 | Löwe | lion
🐮 | Kuh | cow
🐂 | Stier, Ochse | bull, ox
🐷 | Schwein | pig
🐑 | Schaf | sheep
🐐 | Ziege | goat
🐴 | Pferd | horse
🫏 | Esel | donkey
🐔 | Huhn, Henne | hen
🐣 | Küken | chick
🐦 | Vogel | bird
🦆 | Ente |
🦅 | Adler | eagle
🦉 | Eule | owl
🦜 | Papagei | parrot
🐧 | Pinguin | penguin
🦢 | Schwan | swan
🕊️ | Taube, Frieden | dove, pigeon, peace
🐺 | Wolf | wolf
🐗 | Wildschwein | wild boar
🦌 | Hirsch, Reh | deer
🐘 | Elefant | elephant
🦒 | Giraffe | giraffe
🦓 | Zebra | zebra
🐪 | Kamel | camel
🦘 | Känguru | kangaroo
🐒 | Affe | monkey
🦍 | Gorilla | gorilla
🦇 | Fledermaus |
🦔 | Igel | hedgehog
🐿️ | Eichhörnchen | squirrel
🐢 | Schildkröte | turtle, tortoise
🐸 | Frosch | frog
🐊 | Krokodil | crocodile
🦎 | Eidechse | lizard
🐉 | Drache | dragon
🦕 | Dinosaurier | dinosaur
🐟 | Fisch | fish
🐠 | Aquarium | aquarium
🐬 | Delfin, Delphin | dolphin
🐳 | Wal | whale
🦈 | Hai | shark
🐙 | Tintenfisch, Krake | octopus
🦐 | Garnele | shrimp, prawn
🐌 | Schnecke, langsam | snail, slow
🦋 | Schmetterling | butterfly
🐝 | Biene | bee
🐜 | Ameise | ant
🐞 | Marienkäfer | ladybird, ladybug
🪲 | Käfer | beetle
🕷️ | Spinne | spider
🦟 | Mücke | mosquito
🪱 | Wurm | worm
🐾 | Haustier, Tier, Pfote | pet, animal, paw
🌳 | Baum, Park | tree
🌲 | Wald, Tanne | forest, woods
🌴 | Palme | palm tree
🌵 | Kaktus | cactus
🌱 | Pflanze, wachsen | grow
🍀 | Glück, Klee | luck, clover, lucky
🍂 | Herbst | autumn
🌷 | Tulpe, Frühling | tulip
🌹 | Rose | rose
🌻 | Sonnenblume | sunflower
🌸 | Blüte | blossom
🌼 | Blume | flower
💐 | Blumenstrauß, Blumen | bouquet, flowers
🍄 | Pilz, Pilze | mushroom, mushrooms
🌾 | Getreide, Weizen | wheat
🌍 | Welt | world
🗺️ | Landkarte, Stadtplan | map
🧭 | Kompass | compass
🏔️ | Gebirge, Berge | mountains
⛰️ | Berg | mountain
🌋 | Vulkan | volcano
🏜️ | Wüste | desert
🏝️ | Insel | island
🏖️ | Strand, Urlaub | beach, vacation
🏕️ | Camping, Campingplatz, zelten | camping, campsite
⛺ | Zelt | tent
🌊 | Meer, Welle, Ozean | sea, ocean
🏞️ | Landschaft, Fluss, Natur | landscape, river, nature
☀️ | Sonne, sonnig, Sommer | sun, sunny, summer
🌤️ | Wetter | weather
☁️ | Wolke, bewölkt | cloud, cloudy
🌧️ | Regen, regnen, regnerisch | rain, rainy
⛈️ | Gewitter | thunderstorm
⚡ | Blitz, Strom | lightning, electricity
❄️ | Schnee, schneien, Winter, Schneeflocke | snow, winter, snowflake
⛄ | Schneemann | snowman
🌬️ | Wind, windig | windy
🌪️ | Sturm, Tornado | storm, tornado
🌫️ | Nebel, neblig | fog, foggy
🌈 | Regenbogen | rainbow
🌡️ | Temperatur, Thermometer | temperature, thermometer
🔥 | Feuer, heiß, brennen | fire, hot, burn
🧊 | kalt, Eiswürfel | ice cube
💧 | Wasser, Tropfen | water, drop
💦 | nass | wet
🌙 | Mond | moon
🌃 | Nacht | night
⭐ | Stern |
🌠 | Sternschnuppe | shooting star
🌌 | Weltall, Universum | universe
🪐 | Planet | planet
🌅 | Sonnenaufgang, Morgen | sunrise, morning
🌇 | Sonnenuntergang, Abend | sunset, evening
🚀 | Rakete | rocket
🛰️ | Satellit | satellite
🍎 | Apfel | apple
🍐 |  | pear
🍊 | Orange, Apfelsine, Mandarine | tangerine
🍋 | Zitrone | lemon
🍌 | Banane | banana
🍉 | Wassermelone, Melone | watermelon
🍇 | Traube, Trauben, Weintraube, Weintrauben | grape, grapes
🍓 | Erdbeere, Erdbeeren | strawberry, strawberries
🫐 | Heidelbeere, Blaubeere | blueberry
🍒 | Kirsche, Kirschen | cherry, cherries
🍑 | Pfirsich | peach
🥭 | Mango | mango
🍍 | Ananas | pineapple
🥥 | Kokosnuss | coconut
🥝 | Kiwi |
🍏 | Obst | fruit
🍅 | Tomate, Tomaten | tomato
🍆 | Aubergine | eggplant, aubergine
🥑 | Avocado | avocado
🥦 | Brokkoli | broccoli
🥬 | Salat, Kopfsalat, Gemüse | lettuce, vegetable, vegetables
🥒 | Gurke | cucumber
🌶️ | Chili | spicy, chilli
🫑 | Paprika | bell pepper
🌽 | Mais | corn
🥕 | Karotte, Möhre, Karotten | carrot
🧄 | Knoblauch | garlic
🧅 | Zwiebel, Zwiebeln | onion
🥔 | Kartoffel, Kartoffeln | potato, potatoes
🍠 | Süßkartoffel | sweet potato
🫘 | Bohne, Bohnen | beans
🥜 | Erdnuss, Nuss, Nüsse | peanut
🌰 | Kastanie | chestnut
🍞 | Brot | bread
🥐 | Croissant | croissant
🥖 | Baguette | baguette
🥯 | Bagel | bagel
🥨 | Brezel, Breze | pretzel
🧀 | Käse | cheese
🥚 | Ei, Eier | egg, eggs
🍳 | Spiegelei, braten, Pfanne | fried egg, frying pan, fry
🥞 | Pfannkuchen | pancake, pancakes
🥓 | Speck | bacon
🥩 | Fleisch, Steak, Rindfleisch | meat, steak, beef
🍗 | Hähnchen |
🌭 | Wurst, Würstchen, Hotdog | sausage, hot dog
🍔 | Hamburger | hamburger, burger
🍟 | Pommes, Pommes frites | French fries, chips
🍕 | Pizza | pizza
🥪 | Sandwich | sandwich
🥙 | Döner | kebab
🥗 | Salatteller | salad
🍲 | Suppe, Eintopf, kochen | soup, stew, cook
🍝 | Nudeln, Spaghetti, Pasta | noodles, spaghetti, pasta
🍚 | Reis | rice
🍣 | Sushi | sushi
🧈 | Butter | butter
🧂 | Salz, salzig | salt, salty
🍯 | Honig | honey
🥛 | Milch | milk
🍼 | Babyflasche | baby bottle
☕ | Kaffee | coffee
🍵 | Tee | tea
🧃 | Saft | juice
🥤 | Limonade, Cola, trinken | lemonade, drink
🍺 | Bier | beer
🍻 | prost, Prost, Kneipe | cheers
🍷 | Wein, Rotwein | wine
🥂 | Sekt, anstoßen | champagne
🍸 | Cocktail | cocktail
🍾 | Champagner |
🍰 | Kuchen, Dessert, Nachtisch | dessert
🎂 | Geburtstag, Torte, Geburtstagstorte | cake, birthday
🧁 | Muffin | cupcake, muffin
🥧 |  | pie
🍪 | Keks, Kekse, Plätzchen | cookie, biscuit
🍩 | Donut | doughnut, donut
🍫 | Schokolade | chocolate
🍬 | Bonbon, Süßigkeit, Süßigkeiten, süß | candy, sweets, sweet
🍭 | Lutscher | lollipop
🍿 | Popcorn | popcorn
🍽️ | Essen, essen, Teller, Restaurant, Mittagessen, Abendessen, Mahlzeit, hungrig, Hunger | eat, food, plate, restaurant, lunch, dinner, meal, hungry
🥣 | Müsli, Schüssel, Frühstück | cereal, bowl, breakfast
🍴 | Besteck, Gabel | cutlery, fork
🥄 | Löffel | spoon
🔪 | Messer | knife
🫖 | Teekanne, Kanne | teapot
🍽️ | Geschirr | dishes
🫙 | Marmeladenglas | jar
🏠 | Haus | house
🏡 | Zuhause, Heim | home
🏢 | Gebäude, Büro, Firma, Hochhaus | building, office, company
🏬 | Kaufhaus, Einkaufszentrum | department store, shopping mall
🏪 | Kiosk | convenience store
🛒 | Supermarkt, einkaufen, Einkaufswagen, Einkauf | supermarket, shopping, shopping cart
🛍️ | shoppen, Einkaufstasche, kaufen | buy
🏫 | Schule | school
🎓 | Universität, Studium, Abschluss, studieren | university, graduation, graduate
🏥 | Krankenhaus, Klinik | hospital, clinic
💊 | Tablette, Medikament, Pille, Medizin, Tabletten | pill, tablet, medicine
💉 | Spritze, Impfung, impfen | injection, syringe, vaccination
🩹 | Verband | plaster, band-aid
🩺 | Stethoskop, Untersuchung | stethoscope
🚑 | Krankenwagen | ambulance
🚒 | Feuerwehr | fire engine, fire truck
🚓 | Polizeiauto | police car
🏦 | Sparkasse |
🏧 | Geldautomat | ATM, cash machine
🏨 | Hotel | hotel
🏤 | Post, Postamt | post office
🏭 | Fabrik | factory
⛪ | Kirche | church
🕌 | Moschee | mosque
🕍 | Synagoge | synagogue
🏰 | Burg | castle
🏛️ | Museum | museum
🏟️ | Stadion | stadium
🎪 | Zirkus | circus
🎢 | Achterbahn, Freizeitpark | roller coaster, amusement park
🏙️ | Stadt, Großstadt | city
🏘️ | Dorf | village
🌉 | Brücke | bridge
⛲ | Brunnen | fountain
🗽 | Freiheit | freedom
🗼 | Turm | tower
🚪 | Tür | door
🪟 | Fenster | window
🪜 |  | ladder
🛏️ | Bett, Schlafzimmer | bed, bedroom
🛋️ | Sofa, Couch, Wohnzimmer | sofa, couch, living room
🪑 | Stuhl, sitzen | sit
🪞 | Spiegel | mirror
🖼️ | Bild, Gemälde | picture, painting
💡 | Lampe, Glühbirne, Idee, Licht | lamp, idea, light bulb
🕯️ | Kerze | candle
🧹 | Besen, putzen, fegen | broom, sweep
🧽 | Schwamm | sponge
🧺 | Korb, Wäsche | basket, laundry
🪣 | Eimer | bucket
🗑️ | Müll, Mülleimer, Abfall | rubbish, trash, garbage, bin
♻️ | Recycling, recyceln | recycling, recycle
🔑 | Schlüssel | key
🔒 |  | lock
🔓 | offen | unlock
🔨 | Hammer | hammer
🪚 | Säge |
🪛 | Schraubenzieher, Schraubendreher | screwdriver
🔧 | Schraubenschlüssel, reparieren, Reparatur | wrench, spanner, repair, fix
🔩 | Schraube | screw
🧰 | Werkzeug, Werkzeugkasten | tool, tools, toolbox
✂️ | Schere, schneiden | scissors, cut
🧵 | Faden | thread
🪡 | Nadel, nähen | needle, sew
🧶 | Wolle, stricken | wool, knit
🪢 | Knoten, Seil | knot, rope
🔌 | Stecker, Steckdose | plug, socket
🔋 | Batterie, Akku | battery
🔦 | Taschenlampe | torch, flashlight
🧯 | Feuerlöscher | fire extinguisher
🎁 | Geschenk, schenken | gift
🎈 | Luftballon, Ballon | balloon
🎉 | Party, Feier, feiern, Fest, Glückwunsch, herzlichen Glückwunsch, Silvester | party, celebrate, celebration, congratulations
🎄 | Weihnachten, Weihnachtsbaum | Christmas, Christmas tree
🎆 | Feuerwerk | fireworks
🎃 | Kürbis, Halloween | pumpkin, Halloween
🐇 | Ostern, Osterhase | Easter
👕 | T-Shirt, Kleidung | T-shirt, clothes, clothing
👔 | Hemd, Krawatte | shirt
👚 | Bluse | blouse
👖 | Hose, Jeans | trousers, jeans
🩳 | kurze Hose, Shorts | shorts
👗 | Kleid | dress
🧥 | Jacke, Mantel | jacket, coat
🧦 | Socke, Socken, Strumpf | sock, socks
🧤 | Handschuh, Handschuhe | glove, gloves
🧣 | Schal | scarf
🧢 | Mütze | cap
🎩 | Hut | hat
👟 | Schuh, Schuhe, Turnschuh, Turnschuhe | shoe, shoes, trainers, sneakers
👢 | Stiefel | boot, boots
🩴 | Hausschuhe | slippers, flip-flops
👠 | Stöckelschuh | high heels
👙 | Bikini, Badeanzug | bikini, swimsuit
🩲 | Unterhose, Unterwäsche | underwear
👓 | Brille |
🕶️ | Sonnenbrille | sunglasses
👜 | Handtasche, Tasche | handbag, purse
🎒 | Rucksack, Schultasche | backpack, rucksack, schoolbag
🧳 | Koffer, Gepäck, Reise, reisen | suitcase, luggage, travel
☂️ | Regenschirm | umbrella
👛 | Geldbeutel, Portemonnaie, Geldbörse | wallet
💎 | Diamant, Schmuck | diamond, jewellery, jewelry
💰 | Geld | money
💶 | Euro, Geldschein, bezahlen, zahlen | euro, pay
🪙 | Münze | coin
💸 | teuer, Kosten | expensive
💳 | Kreditkarte | credit card
🧾 | Rechnung, Quittung | receipt, bill
🚗 | Auto, Wagen, fahren | car, drive
🚕 | Taxi | taxi
🚌 | Bus | bus
🚏 | Bushaltestelle, Haltestelle | bus stop
🚋 | Straßenbahn | tram
🚇 | U-Bahn | underground, subway
🚆 | Zug, Bahn |
🚉 | Bahnhof | station, train station
🚚 | Lastwagen, LKW, Lkw, Umzug | lorry, truck
🚜 | Traktor | tractor
🏍️ | Motorrad | motorcycle, motorbike
🛵 | Roller, Motorroller | scooter
🚲 | Fahrrad | bicycle, bike
🛴 | Tretroller |
✈️ | Flugzeug, fliegen, Flug | plane, airplane, flight
🛫 | Flughafen, Abflug | airport, departure
🛬 | Landung, landen | landing
🚁 | Hubschrauber | helicopter
🚢 | Schiff | ship
⛵ | Segelboot, segeln, Boot | boat, sail, sailing
⛴️ | Fähre | ferry
⚓ | Anker, Hafen | anchor, harbour, harbor
🚦 | Ampel | traffic lights, traffic light
🛣️ | Autobahn, Straße | motorway, highway, road
🚧 | Baustelle | construction site
⛽ | Tankstelle, tanken, Benzin | petrol station, gas station, petrol
🅿️ | Parkplatz, parken | car park, parking lot
🛑 | Stopp, stoppen, halt | stop
🎫 | Ticket, Eintrittskarte, Fahrkarte | ticket
🛂 | Reisepass, Passkontrolle | passport
🪪 | Ausweis, Personalausweis, Führerschein | ID card, driving licence, identity card
⌚ | Armbanduhr | wristwatch
⏰ | Wecker, aufwachen | alarm clock, wake up
🕐 | Uhr, Uhrzeit | clock
⏱️ | Stoppuhr, schnell | stopwatch
⏳ | Zeit, warten | time, wait
📅 | Kalender, Datum, Termin | calendar, appointment
📱 | Handy, Smartphone | mobile phone, smartphone, cell phone
☎️ | Telefon, telefonieren | telephone, phone
💻 | Laptop, Computer | laptop, computer
🖥️ | Bildschirm, Monitor | screen, monitor
⌨️ | Tastatur | keyboard
🖨️ | Drucker, drucken | printer
📷 | Kamera, Fotoapparat, Foto, fotografieren | camera, photo
📺 | Fernseher, Fernsehen, fernsehen | television, TV
📻 | Radio | radio
🎧 | Kopfhörer | headphones
🎤 | Mikrofon, singen, Sänger, Sängerin | microphone, sing, singer
🔊 | laut, Lautsprecher | loud, loudspeaker
🔇 | stumm | mute
📧 | E-Mail, Mail | email, e-mail
✉️ | Brief, Umschlag, Briefumschlag | envelope
📮 | Briefkasten | postbox, mailbox
📦 | Paket, Karton | parcel, package, box
📖 | lesen, Leser | read, reader
📚 | Bücher, Bibliothek, Bücherei, lernen | books, library, study, learn
📕 | Buch |
📓 | Heft, Notizbuch, Tagebuch | notebook, diary
📰 | Zeitung, Nachrichten | newspaper, news
📄 | Dokument, Papier, Formular | document, paper
📝 | Prüfung, Test, Notiz, Hausaufgabe, Hausaufgaben | exam, test, homework
✏️ | Bleistift, zeichnen | pencil
🖊️ | Kugelschreiber, Stift, Kuli | pen
✍️ | schreiben, unterschreiben, Unterschrift, Schriftsteller | write, signature, writer
🖍️ | Buntstift | crayon
📏 | Lineal, messen |
📎 | Büroklammer | paper clip
📌 | Reißzwecke |
🗂️ | Ordner | folder
🧮 | rechnen | calculate
➕ | plus | plus
➖ | minus | minus
🔬 | Mikroskop, Wissenschaft, Forschung | microscope, science, research
🔭 | Teleskop, Fernrohr | telescope
🧪 | Chemie, Experiment, Labor | chemistry, experiment, laboratory
🧲 | Magnet | magnet
🎨 | malen, Kunst, Farbe, Farben | art, colour, color
🎵 | Musik, Lied | music, song
🎸 | Gitarre | guitar
🎹 | Klavier | piano
🎻 | Geige, Violine | violin
🥁 | Trommel, Schlagzeug | drum, drums
🎺 | Trompete | trumpet
🎷 | Saxofon, Saxophon | saxophone
🎭 | Theater, Schauspieler, Schauspielerin | theatre, theater, actor, actress
🎬 | Film, Kino, Regisseur | film, movie, cinema
🎮 | Videospiel, Computerspiel | video game
🎲 | Würfel, spielen, Spiel, Brettspiel | dice, board game
🧩 | Puzzle | puzzle, jigsaw
♟️ | Schach | chess
🃏 | Kartenspiel | card game
🧸 | Teddybär, Spielzeug | teddy bear, toy
🪆 | Puppe | doll
🪁 | Drachen steigen lassen | kite
⚽ | Fußball | football, soccer
⚽ | Ball | ball
🏀 | Basketball | basketball
🏐 | Volleyball | volleyball
🎾 | Tennis, Tennisschläger | tennis
🏓 | Tischtennis | table tennis
🏸 | Badminton, Federball | badminton
🏒 | Eishockey | ice hockey
🥊 | boxen | boxing
🏅 | Medaille | medal
🏆 | gewinnen, Pokal, Sieger, Gewinner, Sieg | win, trophy, winner, victory
🎯 | Ziel | goal, target
🚬 | rauchen, Zigarette | smoke, cigarette
🚭 | Nichtraucher, Rauchen verboten | non-smoking
🚫 | verboten, Verbot | forbidden, prohibited
⚠️ | Vorsicht, Gefahr, gefährlich, Achtung | danger, dangerous, warning, careful
✅ | richtig, fertig | correct, done
❌ | falsch, Fehler | wrong, incorrect, mistake
❓ | Frage, fragen | question, ask
🔍 | suchen, Lupe | search, magnifying glass
🔔 | Klingel, Glocke, klingeln | bell
📢 | rufen, Durchsage | announcement, shout
🚩 | Fahne, Flagge | flag
💣 | Bombe | bomb
🔫 | Pistole, Waffe | gun, weapon
⚔️ | Krieg, Schwert, kämpfen, Kampf | war, sword, fight
🛡️ | schützen, Schutz | shield, protect, protection
💥 | Explosion, explodieren, Unfall | explosion, explode
⚖️ | Waage, Gerechtigkeit, wiegen | scales, justice, weigh
💔 | Liebeskummer, sich trennen, Trennung | heartbreak
⚰️ | Sarg, Beerdigung | coffin, funeral
🪦 | Grab, Friedhof | grave, cemetery
🤰 | schwanger, Schwangerschaft | pregnant, pregnancy
♿ | Rollstuhl, behindert | wheelchair
🔴 | rot | red
🔵 | blau | blue
🟢 | grün | green
🟡 | gelb | yellow
🟠 | orange |
🟣 | lila, violett | purple
🟤 | braun | brown
⚫ | schwarz | black
⚪ | weiß | white
💗 | rosa, pink | pink
⬆️ | oben, hoch | up
⬇️ | unten | down
⬅️ | links |
➡️ | rechts, geradeaus |
🔄 | Wiederholung, wiederholen | repeat
🆕 | neu | new
🆓 | kostenlos, gratis | free of charge
1️⃣ | eins | one
2️⃣ | zwei | two
3️⃣ | drei | three
4️⃣ | vier | four
5️⃣ | fünf | five
6️⃣ | sechs | six
7️⃣ | sieben | seven
8️⃣ | acht | eight
9️⃣ | neun | nine
🔟 | zehn | ten
💯 | hundert | hundred
🇩🇪 | Deutschland, Deutsch, deutsch | Germany, German
🇦🇹 | Österreich | Austria
🇨🇭 | Schweiz | Switzerland
🇫🇷 | Frankreich, Französisch | France, French
🇮🇹 | Italien, Italienisch | Italy, Italian
🇪🇸 | Spanien, Spanisch | Spain, Spanish
🇬🇧 | England, Großbritannien, Englisch | England, Great Britain
🇺🇸 | USA, Amerika | USA, America
🇹🇷 | Türkei, Türkisch | Turkey, Turkish
🇮🇷 | Iran | Iran
🇵🇱 | Polen | Poland
🇬🇷 | Griechenland | Greece
🇷🇺 | Russland | Russia
🇨🇳 | China | China
🇯🇵 | Japan | Japan
🇪🇺 | Europa | Europe
`;

/** Words with more than one meaning: the card's back decides. A sense counts
 * when the back contains one of its words; no match, no emoji. */
export const SENSES: Record<"de" | "en", Record<string, [emoji: string, inBack: string[]][]>> = {
  de: {
    Bank: [["🏦", ["بانک", "financial", "savings"]], ["🪑", ["نیمکت", "bench"]]],
    Schloss: [["🏰", ["قلعه", "قصر", "کاخ", "castle", "palace"]], ["🔒", ["قفل", "lock"]]],
    Birne: [["🍐", ["گلابی", "pear"]], ["💡", ["لامپ", "bulb"]]],
    Karte: [["🗺️", ["نقشه", "map"]], ["🎫", ["بلیت", "بلیط", "ticket"]], ["🃏", ["ورق", "playing"]], ["💳", ["کارت", "card"]]],
    Blatt: [["🍃", ["برگ", "leaf"]], ["📄", ["ورق", "کاغذ", "sheet", "paper"]]],
    Hahn: [["🐓", ["خروس", "rooster", "cock"]], ["🚰", ["شیر", "tap", "faucet"]]],
    Decke: [["🛌", ["پتو", "لحاف", "blanket"]]],
    Gericht: [["⚖️", ["دادگاه", "court"]], ["🍽️", ["غذا", "خوراک", "dish", "meal"]]],
    Maus: [["🖱️", ["کامپیوتر", "رایانه", "ماوس", "computer"]], ["🐭", ["موش", "mouse"]]],
    Schlange: [["🐍", ["مار", "snake"]], ["🧍🧍🧍", ["صف", "queue", "line"]]],
    Strauß: [["💐", ["دسته", "bouquet", "bunch"]]],
    Tor: [["🥅", ["گل", "goal"]]],
    Leiter: [["🪜", ["نردبان", "ladder"]]],
    See: [["🌊", ["دریا", "sea"]], ["🏞️", ["lake"]]],
    Rock: [["🎸", ["راک", "music"]]],
    Schild: [["🪧", ["تابلو", "sign"]], ["🛡️", ["سپر", "shield"]]],
    Eis: [["🍦", ["بستنی", "ice cream"]], ["🧊", ["یخ", "ice"]]],
    Tafel: [["🍫", ["شکلات", "chocolate"]]],
    Nagel: [["🔨", ["میخ"]], ["💅", ["ناخن", "fingernail"]]],
    Pflaster: [["🩹", ["چسب", "plaster", "band-aid"]]],
    Kater: [["🐈", ["گربه", "tomcat", "male cat"]]],
    Note: [["🎵", ["نت", "music"]]],
    Pass: [["🛂", ["پاسپورت", "گذرنامه", "passport"]]],
    Glas: [["🥛", ["لیوان", "drinking", "glass"]]],
    Tasse: [["☕", ["فنجان", "لیوان", "cup"]]],
    Flasche: [["🍾", ["بطری", "bottle"]]],
    Krebs: [["🦀", ["خرچنگ", "crab"]]],
    Erde: [["🌍", ["زمین", "earth"]]],
    Feder: [["🪶", ["پر", "feather"]]],
    Kette: [["📿", ["گردنبند", "necklace"]], ["⛓️", ["زنجیر", "chain"]]],
    Ring: [["💍", ["انگشتر", "حلقه", "ring"]]],
    Topf: [["🍲", ["قابلمه", "pot"]]],
    Fliege: [["🪰", ["مگس", "fly"]]],
    Himmel: [["🌤️", ["آسمان", "sky"]]],
    Rad: [["🚲", ["دوچرخه", "bike", "bicycle"]], ["🛞", ["چرخ", "wheel"]]],
    Drachen: [["🪁", ["بادبادک", "kite"]], ["🐉", ["اژدها", "dragon"]]],
    sauer: [["🍋", ["ترش", "sour"]], ["😠", ["عصبانی", "دلخور", "angry", "annoyed", "cross"]]],
    scharf: [["🌶️", ["تند", "spicy", "hot"]], ["🔪", ["تیز", "sharp"]]],
    Freund: [["🧑‍🤝‍🧑", ["دوست", "friend"]]],
    Freundin: [["👭", ["دوست", "friend"]]],
  },
  en: {
    bank: [["🏦", ["بانک", "bank", "geldinstitut", "sparkasse"]]],
    bat: [["🦇", ["خفاش", "fledermaus"]]],
    bear: [["🐻", ["خرس", "bär"]]],
    book: [["📕", ["کتاب", "buch"]]],
    chair: [["🪑", ["صندلی", "stuhl"]]],
    chicken: [["🐔", ["مرغ", "huhn", "hähnchen"]]],
    cup: [["☕", ["فنجان", "لیوان", "tasse"]]],
    duck: [["🦆", ["اردک", "ente"]]],
    fall: [["🍂", ["پاییز", "herbst"]]],
    fly: [["🪰", ["مگس", "fliege"]], ["✈️", ["پرواز", "fliegen"]]],
    glass: [["🥛", ["لیوان", "trinkglas"]]],
    glasses: [["👓", ["عینک", "brille"]]],
    ice: [["🧊", ["یخ", "eis"]]],
    leaf: [["🍃", ["برگ", "blatt"]]],
    cold: [["🥶", ["سرد", "kalt"]], ["🤧", ["سرماخوردگی", "erkältung"]]],
    form: [["📄", ["فرم", "formular"]]],
    left: [["⬅️", ["چپ", "links"]]],
    orange: [["🍊", ["پرتقال", "apfelsine"]], ["🟠", ["نارنجی"]]],
    plant: [["🌱", ["گیاه", "pflanze"]], ["🏭", ["کارخانه", "fabrik"]]],
    ruler: [["📏", ["خط‌کش", "خط کش", "lineal"]]],
    saw: [["🪚", ["اره", "säge"]]],
    space: [["🌌", ["فضا", "weltall", "weltraum"]]],
    tie: [["👔", ["کراوات", "krawatte"]]],
    letter: [["✉️", ["نامه", "brief"]], ["🔤", ["حرف", "buchstabe"]]],
    light: [["💡", ["نور", "چراغ", "licht"]], ["🪶", ["سبک", "leicht"]]],
    nail: [["💅", ["ناخن"]], ["🔨", ["میخ"]]],
    present: [["🎁", ["هدیه", "کادو", "geschenk"]]],
    right: [["➡️", ["سمت راست", "rechts"]], ["✅", ["درست", "صحیح", "richtig"]]],
    ring: [["💍", ["انگشتر", "حلقه"]]],
    spring: [["🌷", ["بهار", "frühling"]]],
    star: [["⭐", ["ستاره", "stern"]]],
    train: [["🚆", ["قطار", "zug"]]],
    watch: [["⌚", ["ساعت", "armbanduhr"]], ["👀", ["تماشا", "نگاه", "schauen"]]],
    wave: [["🌊", ["موج", "welle"]], ["👋", ["دست تکان", "winken"]]],
    wind: [["🌬️", ["باد", "wind"]]],
  },
};
