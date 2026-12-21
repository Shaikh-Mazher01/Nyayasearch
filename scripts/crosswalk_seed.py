"""Engineering-draft crosswalk seed. NOT legal authority.

Every row was written by the engineering team from secondary knowledge of the old Acts. It is used only as a candidate:
scripts/build_crosswalk.py checks the NEW-law side against the ingested BNS / BNSS / BSA text (section exists, subsection
marker exists, heading similarity). Nothing here is `human_verified`; a qualified reviewer must confirm each row against
the Gazette text (docs/DATA_VERIFICATION.md).

Row format:  old_act | old_ref | old heading (as recalled) | new_act | new_ref | status | optional reason
status: d direct_equivalent, p partial_equivalent, m multiple_corresponding, c consolidated, s split, x modified,
        n new_provision (old_act empty), z no_direct_equivalent (new_act empty)
"""
IPC = """
IPC|405|Criminal breach of trust|BNS|316(1)|d
IPC|406|Punishment for criminal breach of trust|BNS|316(2)|x|Punishment clause moved into a subsection; term reported as changed (secondary source)
IPC|407|Criminal breach of trust by carrier, wharfinger, etc.|BNS|316(3)|d
IPC|408|Criminal breach of trust by clerk or servant|BNS|316(4)|d
IPC|409|Criminal breach of trust by public servant, or by banker, merchant or agent|BNS|316(5)|d
IPC|410|Stolen property|BNS|317(1)|d
IPC|411|Dishonestly receiving stolen property|BNS|317(2)|d
IPC|415|Cheating|BNS|318(1)|d
IPC|416|Cheating by personation|BNS|319(1)|d
IPC|417|Punishment for cheating|BNS|318(2)|x|Punishment moved into a subsection; term reported as changed (secondary source)
IPC|418|Cheating with knowledge that wrongful loss may ensue to person whose interest offender is bound to protect|BNS|318(3)|x
IPC|419|Punishment for cheating by personation|BNS|319(2)|x
IPC|420|Cheating and dishonestly inducing delivery of property|BNS|318(4)|x|Secondary sources claim only the punishment differs; no old-law text is ingested, so this cannot be checked here
IPC|421|Dishonest or fraudulent removal or concealment of property to prevent distribution among creditors|BNS|320|d
IPC|422|Dishonestly or fraudulently preventing debt being available for creditors|BNS|321|d
IPC|423|Dishonest or fraudulent execution of deed of transfer containing false statement of consideration|BNS|322|d
IPC|424|Dishonest or fraudulent removal or concealment of property|BNS|323|d
IPC|463|Forgery|BNS|336(1)|d
IPC|464|Making a false document|BNS|335|d
IPC|465|Punishment for forgery|BNS|336(2)|d
IPC|466|Forgery of record of Court or of public register|BNS|337|d
IPC|467|Forgery of valuable security, will, etc.|BNS|338|d
IPC|468|Forgery for purpose of cheating|BNS|336(3)|d
IPC|469|Forgery for purpose of harming reputation|BNS|336(4)|d
IPC|470|Forged document or electronic record|BNS|340(1)|d
IPC|471|Using as genuine a forged document or electronic record|BNS|340(2)|d
IPC|474|Having possession of document described in section 466 or 467, knowing it to be forged and intending to use it as genuine|BNS|339|d
IPC|34|Acts done by several persons in furtherance of common intention|BNS|3(5)|d
IPC|120B|Punishment of criminal conspiracy|BNS|61(2)|x
IPC|511|Punishment for attempting to commit offences punishable with imprisonment for life or other imprisonment|BNS|62|d
IPC|378|Theft|BNS|303(1)|d
IPC|379|Punishment for theft|BNS|303(2)|x
IPC|383|Extortion|BNS|308(1)|d
IPC|124A|Sedition|BNS|152|x|Not a re-enactment: BNS 152 uses different language; compare the full text
IPC|377|Unnatural offences||| z|No corresponding provision identified in the indexed BNS (draft; reviewer must confirm)
IPC|497|Adultery||| z|No corresponding provision identified in the indexed BNS (draft; reviewer must confirm)
"""
CRPC = """
CRPC|41|When police may arrest without warrant|BNSS|35|d
CRPC|41B|Procedure of arrest and duties of officer making arrest|BNSS|36|d
CRPC|41D|Right of arrested person to meet an advocate of his choice during interrogation|BNSS|38|d
CRPC|46|Arrest how made|BNSS|43|d
CRPC|47|Search of place entered by person sought to be arrested|BNSS|44|d
CRPC|48|Pursuit of offenders into other jurisdictions|BNSS|45|d
CRPC|49|No unnecessary restraint|BNSS|46|d
CRPC|50|Person arrested to be informed of grounds of arrest and of right to bail|BNSS|47|d
CRPC|51|Search of arrested persons|BNSS|49|d
CRPC|52|Power to seize offensive weapons|BNSS|50|d
CRPC|53|Examination of accused by medical practitioner at the request of police officer|BNSS|51|d
CRPC|57|Person arrested not to be detained more than twenty-four hours|BNSS|58|d
CRPC|58|Police to report apprehensions|BNSS|59|d
CRPC|59|Discharge of person apprehended|BNSS|60|d
CRPC|60|Power, on escape, to pursue and retake|BNSS|61|d
CRPC|60A|Arrest to be made strictly according to the Code|BNSS|62|d
CRPC|61|Form of summons|BNSS|63|d
CRPC|62|Summons how served|BNSS|64|d
CRPC|63|Service of summons on corporate bodies and societies|BNSS|65|d
CRPC|64|Service when persons summoned cannot be found|BNSS|66|d
CRPC|65|Procedure when service cannot be effected as before provided|BNSS|67|d
CRPC|66|Service on Government servant|BNSS|68|d
CRPC|67|Service of summons outside local limits|BNSS|69|d
CRPC|68|Proof of service in such cases and when serving officer not present|BNSS|70|d
CRPC|69|Service of summons on witness|BNSS|71|d
CRPC|70|Form of warrant of arrest and duration|BNSS|72|d
CRPC|71|Power to direct security to be taken|BNSS|73|d
CRPC|72|Warrants to whom directed|BNSS|74|d
CRPC|73|Warrant may be directed to any person|BNSS|75|d
CRPC|91|Summons to produce document or other thing|BNSS|94|x|Reviewer must check whether electronic devices and digital records are expressly covered in the new text
CRPC|92|Procedure as to letters and telegrams|BNSS|95|x
CRPC|93|When search-warrant may be issued|BNSS|96|d
CRPC|94|Search of place suspected to contain stolen property, forged documents, etc.|BNSS|97|d
CRPC|97|Search for persons wrongfully confined|BNSS|100|d
CRPC|98|Power to compel restoration of abducted females|BNSS|101|d
CRPC|99|Direction, etc., of search-warrants|BNSS|102|d
CRPC|100|Persons in charge of closed place to allow search|BNSS|103|d
CRPC|101|Disposal of things found in search beyond jurisdiction|BNSS|104|d
CRPC|102|Power of police officer to seize certain property|BNSS|106|d
CRPC|154|Information in cognizable cases|BNSS|173|x|BNSS adds electronic information and preliminary enquiry; compare text
CRPC|155|Information as to non-cognizable cases and investigation of such cases|BNSS|174|d
CRPC|156|Police officer's power to investigate cognizable case|BNSS|175|x
CRPC|157|Procedure for investigation|BNSS|176|x
CRPC|158|Report how submitted|BNSS|177|d
CRPC|160|Police officer's power to require attendance of witnesses|BNSS|179|d
CRPC|161|Examination of witnesses by police|BNSS|180|d
CRPC|162|Statements to police and use thereof|BNSS|181|d
CRPC|163|No inducement to be offered|BNSS|182|d
CRPC|164|Recording of confessions and statements|BNSS|183|x
CRPC|164A|Medical examination of the victim of rape|BNSS|184|d
CRPC|165|Search by police officer|BNSS|185|d
CRPC|166|When officer in charge of police station may require another to issue search-warrant|BNSS|186|d
CRPC|167|Procedure when investigation cannot be completed in twenty-four hours|BNSS|187|x
CRPC|168|Report of investigation by subordinate police officer|BNSS|188|d
CRPC|169|Release of accused when evidence deficient|BNSS|189|d
CRPC|170|Cases to be sent to Magistrate when evidence is sufficient|BNSS|190|d
CRPC|172|Diary of proceedings in investigation|BNSS|192|d
CRPC|173|Report of police officer on completion of investigation|BNSS|193|x
CRPC|174|Police to enquire and report on suicide, etc.|BNSS|194|d
CRPC|175|Power to summon persons|BNSS|195|d
CRPC|176|Inquiry by Magistrate into cause of death|BNSS|196|d
CRPC|190|Cognizance of offences by Magistrates|BNSS|210|d
CRPC|200|Examination of complainant|BNSS|223|x
CRPC|202|Postponement of issue of process|BNSS|225|d
CRPC|203|Dismissal of complaint|BNSS|226|d
CRPC|204|Issue of process|BNSS|227|d
CRPC|205|Magistrate may dispense with personal attendance of accused|BNSS|228|d
CRPC|207|Supply to the accused of copy of police report and other documents|BNSS|230|x
CRPC|208|Supply of copies of statements and documents to accused in other cases triable by Court of Session|BNSS|231|d
CRPC|209|Commitment of case to Court of Session when offence is triable exclusively by it|BNSS|232|d
CRPC|211|Contents of charge|BNSS|234|d
CRPC|212|Particulars as to time, place and person|BNSS|235|d
CRPC|213|When manner of committing offence must be stated|BNSS|236|d
CRPC|311|Power to summon material witness, or examine person present|BNSS|348|d
CRPC|313|Power to examine the accused|BNSS|351|d
"""
IEA = """
IEA|3|Interpretation clause|BSA|2|x|BSA widens 'document'/'evidence' to electronic records; compare text
IEA|5|Evidence may be given of facts in issue and relevant facts|BSA|3|d
IEA|6|Relevancy of facts forming part of same transaction|BSA|4|d
IEA|7|Facts which are the occasion, cause or effect of facts in issue|BSA|5|d
IEA|8|Motive, preparation and previous or subsequent conduct|BSA|6|d
IEA|9|Facts necessary to explain or introduce relevant facts|BSA|7|d
IEA|10|Things said or done by conspirator in reference to common design|BSA|8|d
IEA|11|When facts not otherwise relevant become relevant|BSA|9|d
IEA|12|Facts tending to enable Court to determine amount are relevant in suits for damages|BSA|10|d
IEA|13|Facts relevant when right or custom is in question|BSA|11|d
IEA|14|Facts showing existence of state of mind, or of body or bodily feeling|BSA|12|d
IEA|15|Facts bearing on question whether act was accidental or intentional|BSA|13|d
IEA|16|Existence of course of business when relevant|BSA|14|d
IEA|17|Admission defined|BSA|15|x
IEA|18|Admission by party to proceeding or his agent|BSA|16|d
IEA|19|Admissions by persons whose position must be proved as against party to suit|BSA|17|d
IEA|20|Admissions by persons expressly referred to by party to suit|BSA|18|d
IEA|21|Proof of admissions against persons making them, and by or on their behalf|BSA|19|d
IEA|22|When oral admissions as to contents of documents are relevant|BSA|20|d
IEA|23|Admissions in civil cases, when relevant|BSA|21|d
IEA|24|Confession caused by inducement, threat or promise, when irrelevant in criminal proceeding|BSA|22|x
IEA|25|Confession to police officer not to be proved|BSA|23(1)|d
IEA|27|How much of information received from accused may be proved|BSA|23(2)|d
IEA|30|Consideration of proved confession affecting person making it and others jointly under trial for same offence|BSA|24|d
IEA|31|Admissions not conclusive proof, but may estop|BSA|25|d
IEA|32|Cases in which statement of relevant fact by person who is dead or cannot be found is relevant|BSA|26|x
IEA|33|Relevancy of certain evidence for proving, in subsequent proceeding, the truth of facts therein stated|BSA|27|d
IEA|34|Entries in books of account when relevant|BSA|28|d
IEA|35|Relevancy of entry in public record or an electronic record made in performance of duty|BSA|29|x
IEA|36|Relevancy of statements in maps, charts and plans|BSA|30|d
IEA|45|Opinions of experts|BSA|39|x|BSA widens the expert categories; compare text
IEA|46|Facts bearing upon opinions of experts|BSA|40|d
IEA|47|Opinion as to handwriting, when relevant|BSA|41|x
IEA|51|Grounds of opinion, when relevant|BSA|45|d
IEA|57|Facts of which Court must take judicial notice|BSA|52|d
IEA|58|Facts admitted need not be proved|BSA|53|d
IEA|59|Proof of facts by oral evidence|BSA|54|d
IEA|60|Oral evidence must be direct|BSA|55|d
IEA|61|Proof of contents of documents|BSA|56|d
IEA|62|Primary evidence|BSA|57|x|Explanations on electronic records added; compare text
IEA|63|Secondary evidence|BSA|58|x
IEA|64|Proof of documents by primary evidence|BSA|59|d
IEA|65|Cases in which secondary evidence relating to documents may be given|BSA|60|x
IEA|65A|Special provisions as to evidence relating to electronic record|BSA|62|d
IEA|65B|Admissibility of electronic records|BSA|63|x|Certificate now in a prescribed schedule form and signed also by an expert (verify); compare text
IEA|66|Rules as to notice to produce|BSA|64|d
IEA|67|Proof of signature and handwriting of person alleged to have signed or written document produced|BSA|65|d
IEA|67A|Proof as to electronic signature|BSA|66|d
IEA|101|Burden of proof|BSA|104|d
IEA|102|On whom burden of proof lies|BSA|105|d
IEA|103|Burden of proof as to particular fact|BSA|106|d
IEA|104|Burden of proving fact to be proved to make evidence admissible|BSA|107|d
IEA|105|Burden of proving that case of accused comes within exceptions|BSA|108|d
IEA|106|Burden of proving fact especially within knowledge|BSA|109|d
IEA|107|Burden of proving death of person known to have been alive within thirty years|BSA|110|d
IEA|108|Burden of proving that person is alive who has not been heard of for seven years|BSA|111|d
IEA|111A|Presumption as to certain offences|BSA|115|d
IEA|113A|Presumption as to abetment of suicide by a married woman|BSA|117|d
IEA|113B|Presumption as to dowry death|BSA|118|d
IEA|114|Court may presume existence of certain facts|BSA|119|d
IEA|114A|Presumption as to absence of consent in certain prosecutions for rape|BSA|120|d
IEA|115|Estoppel|BSA|121|d
NEW|||BSA|61|n|Electronic or digital record: express admissibility rule; no single IEA counterpart (reviewer must confirm)
NEW|||BNSS|105|n|Audio-video recording of search and seizure: no CrPC counterpart identified (reviewer must confirm)
"""
