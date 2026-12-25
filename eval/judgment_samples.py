"""Try the judgment rules on sample tens. Readings are hand-labelled, so this tests the rules, not the model.

Run: python -m eval.judgment_samples
"""
from collections import Counter

from app.services.name_ten import judgment

# key: (author, fields, tradition, weight, marks)
B = {line.split("|")[0]: line.split("|")[1:] for line in """
meditations|aurelius|philosophy|roman|3|
enchiridion|epictetus|philosophy|greek|3|
seneca|seneca|philosophy|roman|3|death
republic|plato|philosophy politics|greek|3|
ethics|spinoza|philosophy religion|dutch|3|heresy
liberty|mill|philosophy politics|english|3|
prince|machiavelli|politics|italian|3|heresy
bge|nietzsche|philosophy|german|3|
walden|thoreau|philosophy life_story|american|2|making
discourses|epictetus|philosophy|greek|3|
crime|dostoevsky|literature psychology|russian|3|death
karamazov|dostoevsky|literature religion|russian|3|death
underground|dostoevsky|literature philosophy|russian|3|
demons|dostoevsky|literature politics|russian|3|
idiot|dostoevsky|literature|russian|3|
fathers|turgenev|literature politics|russian|3|
souls|gogol|literature|russian|3|heresy
karenina|tolstoy|literature|russian|3|death
ilyich|tolstoy|literature|russian|3|death
margarita|bulgakov|literature religion|russian|3|heresy joy
artofwar|sun tzu|politics history|chinese|3|wound
onwar|clausewitz|politics history|german|3|wound
laws48|greene|politics|american|1|
rings|musashi|philosophy|japanese|2|wound making
leviathan|hobbes|philosophy politics|english|3|heresy
livy|machiavelli|politics history|italian|3|
thucydides|thucydides|history politics|greek|3|wound
quran|sacred|religion|arabic|3|
gita|sacred|religion philosophy poetry|indian|3|
masnavi|rumi|poetry religion|persian|3|joy
tao|laozi|philosophy poetry|chinese|3|
dhammapada|sacred|religion|indian|3|
confessions|augustine|religion life_story|roman|3|death
prophet|gibran|poetry|lebanese|1|
siddhartha|hesse|literature religion|german|2|
cloud|anon1|religion|english|3|
upanishads|sacred|religion philosophy|indian|3|
atomic|clear|psychology|american|1|
rich|kiyosaki|economics|american|0|
subtle|manson|psychology|american|0|
habits7|covey|psychology|american|1|
grow|hill|economics|american|0|
carnegie|carnegie|psychology|american|1|
alchemist|coelho|literature|brazilian|1|
deepwork|newport|psychology|american|1|
hours4|ferriss|economics|american|0|
frankl|frankl|psychology life_story|austrian|3|death healing
gatsby|fitzgerald|literature|american|2|
mockingbird|lee|literature law|american|2|
1984|orwell|literature politics|english|3|heresy
flies|golding|literature|english|2|
hamlet|shakespeare|drama|english|3|death
catcher|salinger|literature|american|2|heresy
fahrenheit|bradbury|literature|american|2|heresy
mice|steinbeck|literature|american|2|heresy death
animalfarm|orwell|literature politics|english|2|heresy
odyssey|homer|poetry|greek|3|
capital|marx|economics politics|german|3|heresy
wealth|smith|economics|scottish|3|
serfdom|hayek|economics politics|austrian|2|
manifesto|marx|politics economics|german|3|heresy
fanon|fanon|politics psychology|martinican|3|heresy wound
orientalism|said|society history|palestinian|3|
souls_du|du bois|society history|american|3|death
blackjacobins|james|history politics|trinidadian|3|wound
baldwin|baldwin|society life_story|american|3|
malcolm|malcolm x|life_story politics|american|3|
angela|davis|politics society|american|2|
sicp|abelson|technology mathematics|american|3|making
taocp|knuth|technology mathematics|american|3|making
mythical|brooks|technology|american|2|making
pragmatic|hunt|technology|american|1|making
geb|hofstadter|mathematics music philosophy|american|3|
pattern|alexander|art technology|austrian|3|making
everyday|norman|technology psychology|american|2|making
zen|pirsig|philosophy life_story|american|2|making healing
origin|darwin|science|english|3|heresy
kuhn|kuhn|science history|american|3|
galileo|galileo|science|italian|3|heresy
euclid|euclid|mathematics|greek|3|making
muqaddimah|ibn khaldun|history society|arabic|3|
avicenna|avicenna|medicine|persian|3|healing
incoherence|ghazali|philosophy religion|persian|3|
incoherence2|averroes|philosophy religion|andalusi|3|heresy
hayy|ibn tufayl|philosophy literature|andalusi|3|
conference|attar|poetry religion|persian|3|
nights|anon2|literature|arabic|2|joy
aristotle|aristotle|philosophy science|greek|3|
didion|didion|life_story|american|3|death
lewisgrief|lewis|religion life_story|english|2|death
lonesome|macmillan|music life_story|american|1|joy
hafez|hafez|poetry|persian|3|joy
symposium|plato|philosophy|greek|3|joy
kamasutra|vatsyayana|society|indian|2|joy
bird|parker bio|music life_story|american|2|joy
birthtragedy|nietzsche|philosophy music|german|3|
silence|cage|music art|american|3|joy making
decameron|boccaccio|literature|italian|3|joy wound heresy
shakesonnets|shakespeare|poetry|english|3|joy
bodykeeps|van der kolk|medicine psychology|dutch|2|wound healing
plague|camus|literature philosophy|french|3|wound death
emperor|mukherjee|medicine history|american|3|wound healing
hippocrates|hippocrates|medicine|greek|3|healing
allquiet|remarque|literature|german|3|wound heresy death
hp1|rowling|literature|english|1|
hp2|rowling|literature|english|1|
hp3|rowling|literature|english|1|
hp4|rowling|literature|english|1|
hunger|collins|literature|american|1|wound
twilight|meyer|literature|american|0|
percy|riordan|literature|american|1|
hobbit|tolkien|literature|english|2|
narnia|lewis|literature religion|english|2|
littleprince|saint-exupery|literature|french|3|death
achebe|achebe|literature|nigerian|3|
marquez|garcia marquez|literature|colombian|3|
genji|murasaki|literature|japanese|3|
gilgamesh|anon3|poetry|akkadian|3|death
popol|sacred2|religion|mayan|3|
beloved|morrison|literature|american|3|death
""".strip().splitlines()}

RULE = set("republic liberty prince artofwar onwar laws48 leviathan livy thucydides capital serfdom manifesto fanon "
           "blackjacobins malcolm angela 1984 animalfarm muqaddimah demons orientalism".split())
REGION = {"roman": "greek_roman", "greek": "greek_roman", "russian": "eastern_european", "american": "north_american",
          "chinese": "east_asian", "japanese": "east_asian", "arabic": "arabic_persian_turkic",
          "persian": "arabic_persian_turkic", "andalusi": "arabic_persian_turkic", "indian": "south_asian",
          "lebanese": "arabic_persian_turkic", "palestinian": "arabic_persian_turkic",
          "brazilian": "latin_american_caribbean", "colombian": "latin_american_caribbean",
          "martinican": "latin_american_caribbean", "trinidadian": "latin_american_caribbean", "nigerian": "african",
          "akkadian": "ancient_near_east", "mayan": "indigenous_american"}

OPPOSES = [("bge", "republic"), ("bge", "enchiridion"), ("prince", "meditations"), ("underground", "fathers"),
           ("karamazov", "fathers"), ("demons", "fathers"), ("artofwar", "onwar"), ("prince", "republic"),
           ("capital", "wealth"), ("serfdom", "capital"), ("serfdom", "manifesto"), ("incoherence2", "incoherence"),
           ("incoherence", "aristotle"), ("galileo", "aristotle"), ("malcolm", "baldwin"), ("fanon", "wealth"),
           ("birthtragedy", "symposium"), ("orientalism", "nights"), ("kuhn", "origin"), ("geb", "taocp"),
           ("plague", "confessions"), ("achebe", "orientalism"), ("liberty", "leviathan"), ("gita", "dhammapada"),
           ("hippocrates", "plague"), ("silence", "euclid"), ("lewisgrief", "ilyich"), ("orwell", "capital")]
ANSWERS = [("republic", "odyssey"), ("aristotle", "republic"), ("incoherence", "aristotle"),
           ("incoherence2", "incoherence"), ("discourses", "republic"), ("meditations", "discourses"),
           ("seneca", "republic"), ("bge", "republic"), ("capital", "wealth"), ("serfdom", "capital"),
           ("fanon", "capital"), ("blackjacobins", "capital"), ("livy", "republic"), ("leviathan", "thucydides"),
           ("liberty", "republic"), ("karamazov", "confessions"), ("hayy", "aristotle"), ("birthtragedy", "symposium"),
           ("underground", "fathers"), ("kuhn", "galileo"), ("galileo", "aristotle"), ("orientalism", "fanon")]

LISTS = {
    "Stoic shelf": "meditations enchiridion republic ethics liberty prince bge walden discourses seneca",
    "Russian novels": "crime karamazov underground demons idiot fathers souls karenina ilyich margarita",
    "Russian novels, varied": "crime karamazov underground fathers souls karenina ilyich margarita confessions bge",
    "Strategist": "artofwar prince onwar laws48 rings leviathan livy republic meditations thucydides",
    "Seeker": "quran gita masnavi tao dhammapada confessions prophet siddhartha cloud upanishads",
    "Hustle shelf": "atomic rich subtle habits7 grow carnegie alchemist deepwork hours4 frankl",
    "School syllabus": "gatsby mockingbird 1984 flies hamlet catcher fahrenheit mice animalfarm odyssey",
    "Teen fantasy": "hp1 hp2 hp3 hp4 hunger twilight percy hobbit narnia littleprince",
    "Political economy": "capital wealth serfdom manifesto liberty leviathan republic prince orientalism 1984",
    "Black radical tradition": "fanon souls_du blackjacobins baldwin malcolm angela beloved achebe capital orientalism",
    "Programmer": "sicp taocp mythical pragmatic geb pattern everyday zen kuhn hobbit",
    "Islamic philosophy": "quran incoherence incoherence2 hayy aristotle republic muqaddimah avicenna conference masnavi",
    "Grief": "didion lewisgrief ilyich hamlet gilgamesh littleprince seneca beloved frankl confessions",
    "Music and love": "hafez symposium shakesonnets bird silence birthtragedy masnavi decameron kamasutra lonesome",
    "Illness and war": "bodykeeps plague emperor hippocrates allquiet frankl decameron thucydides avicenna confessions",
    "World novels": "achebe marquez genji nights karamazov beloved decameron margarita hayy orientalism",
    "Polymath": "euclid origin galileo kuhn geb republic hamlet capital avicenna silence",
    "Mixed casual": "alchemist 1984 atomic hobbit gatsby littleprince frankl hp1 meditations deepwork",
}


def reading(keys):
    books = [{"fields": B[k][1].split(), "tradition": REGION.get(B[k][2], "western_european"), "weight": int(B[k][3]),
              "marks": B[k][4].split() + (["rule"] if k in RULE else []),
              "sacred": B[k][0].startswith("sacred")} for k in keys]
    links = lambda source: [[keys.index(a), keys.index(b)] for a, b in source if a in keys and b in keys]
    return judgment.check_reading({"books": books, "answers": links(ANSWERS), "opposes": links(OPPOSES)})


def run():
    results = {}
    for name, line in LISTS.items():
        keys = line.split()
        assert len(set(keys)) == 10, name
        items = [{"title": k, "author": B[k][0], "status": "finder"} for k in keys]
        results[name] = judgment.judge(items, reading(keys), True)
    return results


if __name__ == "__main__":
    for name, result in run().items():
        strong = {g: round(v, 2) for g, v in judgment.claims(reading(LISTS[name].split())).items() if v >= .75}
        print(f"{name:26} {result['god'] or '-':8} {result['reason']:17} {result['nearest'] or '':8} {strong}")
    print(Counter(r["god"] or r["reason"] for r in run().values()))
