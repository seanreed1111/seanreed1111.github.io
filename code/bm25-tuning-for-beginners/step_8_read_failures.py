"""Step 8: which report comes first for the tuning questions, and which word put it there?"""

from collections import Counter

from clinical_search import DEFAULT, Bm25Search, load_clinic

clinic = load_clinic()
engine = Bm25Search(clinic)
points = engine.scores(DEFAULT)
first = points.argmax(axis=1)
tuning = [i for i, q in enumerate(clinic.questions) if not q.is_held_out]
wrong = [i for i in tuning if first[i] not in clinic.questions[i].right_reports]
print(f"{len(wrong)} of {len(tuning)} tuning questions have a wrong report first. The most common ones:")
for report, count in Counter(int(first[i]) for i in wrong).most_common(3):
    print(f"  {clinic.report_ids[report]}: first for {count} questions, {len(clinic.reports[report].split())} words")

culprit = Counter(int(first[i]) for i in wrong).most_common(1)[0][0]
fooled = [i for i in wrong if first[i] == culprit]
print("\nSome of the questions it wrongly wins:", [clinic.questions[i].text for i in fooled[:5]])
print("Question words, by how many of those questions have them:",
      Counter(word for i in fooled for word in set(engine.question_words[i])).most_common(4))
insomnia = next(i for i in fooled if clinic.questions[i].code == "G4700")
print("\nThe question", repr(clinic.questions[insomnia].text), "gets these first three reports:")
for place, report in enumerate(points[insomnia].argsort()[::-1][:3], start=1):
    verdict = "right" if int(report) in clinic.questions[insomnia].right_reports else "wrong"
    print(f"  {place}. {clinic.report_ids[report]}: {points[insomnia][report]:.2f} points, {verdict}")

print("\nReports that contain 'unspecified':", sum("unspecified" in r.lower() for r in clinic.reports))
print("Questions that contain it:", sum("unspecified" in q.text.lower() for q in clinic.questions))
