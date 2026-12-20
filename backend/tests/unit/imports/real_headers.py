"""Header rows of the November 2026 files, copied from tests/real_data/header_rows.txt.

Column names only, no cell values.
"""

INVOICE = (
    "Invoice\tUnit Name\tIMEI\tCompany\tCompany Units\tDistributor Units\tGroup Units\t"
    "Service Name\tService Cost\tAddress\tCost\tHours (Month)\tActive Hours\t% Active Time\t"
    "Active Service Cost\tActive Address Cost\tTotal Cost\tStart Utc\tEnd Utc"
).split("\t")

AX = (
    "Κωδ Σύμβασης\tΟμάδα Έργου\tΈργο Κωδικός\tΈργο Όνομα\tΚωδ.Πελ.\tΚωδ.Πελ.Τιμ.\t"
    "Πελάτης Τιμολόγησης\tΣυμφωνία\tΑρ.Γρ.\tJob Number\tΈναρξη JN\tΠεριγραφή\t"
    "Αριθμός οχήματος\tSERIAL\tSIM\tΠάροχος Δικτύου\tΥπηρεσία\tΠεριγραφή\tΙδιότητα Γρ.\t"
    "Ποσότητα\tΤιμή\tΈκπτωση Fix\tΣύνολο\tΠερ.Τιμ/σης\tΚωδ.Τελ.Τιμ.\tΗμ.Τελ.Τιμ.\tΔιακοπή\t"
    "Αναβλήθηκε\tΈναρξη Υπηρεσίας\tΛήξη Υπηρεσίας\tΕξ.Μαζ.Συμφ.\tΕξ.Μαζ.Έργ.\t"
    "Υπόλοιπο Πελάτη\tΔιευθυντής\tΔιαχειριστής\tΥπεύθυνος\tΕργαζόμενος\temail\temail2\t"
    "STATUS\tΓραμμή επιχ/σης\tPRODUCT\tTrans Type"
).split("\t")

UNIT_LISTING = (
    "tag\tCompany\tUnit Name\tUnit Group\tIdentifier\tLast data received\tLast Valid Point\t"
    "Unit SIM\tLast Data Elapsed\tTags\tProduct Type\tTCP\ttest\ttest2\tMake\tModel_1712069\t"
    "Model_1712070\tColor\tVIN\tProduct Info\tYear\tStatus\tCreated Date\tSim Code\t"
    "Tracker Type\tUnit Model\tNotes\tDate Allocated\tInformation"
).split("\t")
