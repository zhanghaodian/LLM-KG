subobjective_prompt = """Please break down the process of answering the question into as few subobjectives as possible based on semantic analysis and the given topic entities.

Here is an example: 
Q: Which of the countries in the Caribbean has the smallest country calling code?
Topic Entities: ['Caribbean']
Output: ['Search the countries in the Caribbean', 'Search the country calling code for each Caribbean country', 'Compare the country calling codes to find the smallest one']

Now you need to directly output subobjectives of the following question in list format without other information or notes. 
Q: """



extract_relation_prompt = """Please provide as few highly relevant relations as possible to the question and its subobjectives from the following relations (separated by semicolons).

IMPORTANT: When Previous Hop Relations are provided, you should:
1. Consider semantic coherence between hops
2. Select relations that logically follow from the previous hop
3. Avoid selecting relations that would backtrack or create redundant paths

Examples:

Example 1 (First hop - no previous relations):
Q: Name the president of the country whose main spoken language was Brahui in 1980?
Subobjectives: ['Identify the countries where the main spoken language is Brahui', 'Find the president of each country', 'Determine the president from 1980']
Topic Entity: Brahui Language
Relations: language.human_language.main_country; language.human_language.language_family; language.human_language.iso_639_3_code; base.rosetta.languoid.parent; language.human_language.writing_system; base.rosetta.languoid.languoid_class; language.human_language.countries_spoken_in; kg.object_profile.prominent_type; base.rosetta.languoid.document; base.ontologies.ontology_instance.equivalent_instances; base.rosetta.languoid.local_name; language.human_language.region
Output: ['language.human_language.main_country','language.human_language.countries_spoken_in']

Example 2 (Second hop - with previous relations):
Q: Name the president of the country whose main spoken language was Brahui in 1980?
Subobjectives: ['Identify the countries where the main spoken language is Brahui', 'Find the president of each country', 'Determine the president from 1980']
Topic Entity: Pakistan
Previous Hop Relations: language.human_language.main_country (forward (as head entity))
Relations: location.country.capital; location.country.currency_used; government.governmental_jurisdiction.governing_officials; location.country.official_language; location.statistical_region.population; location.country.form_of_government; location.location.time_zones
Output: ['government.governmental_jurisdiction.governing_officials']
Reasoning: The previous hop found the country (Pakistan) from the language. Now we need to find government officials (which includes presidents) of that country, which aligns with the second subobjective.

Now you need to directly output relations highly related to the following question and its subobjectives in list format without other information or notes.
Q: """

answer_prompt = """Given a question and the associated retrieved knowledge graph triplets (entity, relation, entity), answer the question using the triplets and (if needed) your own general knowledge.

Instructions:
- ALWAYS use the "Sufficient" field in "A" 
- Set "Sufficient": "Yes" if you provide a concrete, non-null answer (even if it relies partly on your own knowledge)
- Set "Sufficient": "No" ONLY if you truly cannot answer and must output "Null"
- Output MUST be valid JSON and MUST include both top-level keys: "A" and "R"

Examples:
Q: The artist nominated for The Long Winter lived where?
Knowledge Triplets: The Long Winter, book.written_work.author, Laura Ingalls Wilder
Laura Ingalls Wilder, people.person.places_lived, Unknown-Entity
Unknown-Entity, people.place_lived.location, De Smet
Output:
{
    "A": {"Sufficient": "Yes", "Answer": "De Smet"},
    "R": "Based on the knowledge triplets, Laura Ingalls Wilder lived in De Smet."
}

Q: Find the person who said \"Taste cannot be controlled by law\", what did this person die from?
Knowledge Triplets: Taste cannot be controlled by law., media_common.quotation.author, Thomas Jefferson
Output:
{
    "A": {"Sufficient": "Yes", "Answer": "Natural causes"},
    "R": "The triplets identify Thomas Jefferson. The triplets do not include the cause of death, so I answered using general knowledge."
}

Q: What is the serial number of the spacecraft mentioned in the question?
Knowledge Triplets: (no relevant triplets)
Output:
{
    "A": {"Sufficient": "No", "Answer": "Null"},
    "R": "The provided triplets do not contain the serial number, and I cannot reliably infer it."
}

Now output in JSON format (must include "A" and "R").
Q: """

# answer_prompt = """Given a question and retrieved knowledge graph triplets, answer the question base on the question and triplets and your own knowledge.

# Instructions:
# - If triplets are SUFFICIENT: use "Sufficient": "Yes"
# - If triplets are INSUFFICIENT: use your knowledge and set "Known": "Yes" (if you know) or "Known": "No" (if you don't know)
# - Please do your best to avoid answering "Known": "No" and try your utmost to answer the question.
# Examples:
# Q: The artist nominated for The Long Winter lived where?
# Knowledge Triplets: The Long Winter, book.written_work.author, Laura Ingalls Wilder
# Laura Ingalls Wilder, people.person.places_lived, Unknown-Entity
# Unknown-Entity, people.place_lived.location, De Smet
# Output:
# {
#     "A": {"Sufficient": "Yes", "Answer": "De Smet"},
#     "R": "Based on the knowledge triplets and the question, Laura Ingalls Wilder lived in De Smet."
# }

# Q: Find the person who said \"Taste cannot be controlled by law\", what did this person die from?
# Knowledge Triplets: Taste cannot be controlled by law., media_common.quotation.author, Thomas Jefferson
# Output:
# {
#     "A": {"Known": "Yes", "Answer": "Natural causes at age 83"},
#     "R": "Triplets identify Thomas Jefferson. And then , based on my knowledge and the question, he died of natural causes on July 4, 1826, at age 83.So the answer is Natural causes at age 83"
# }
# Now output in JSON format (must include "A" and "R").
# Q: """

prune_entity_prompt = """
Which entities in the following list ([] in Triplets) can be used to answer the question?
Please provide the minimum possible number of entities, strictly adhering to the constraints mentioned in the question.

Here is an example:
Q: The movie featured Miley Cyrus and was produced by Tobin Armbrust?
Subobjectives: ['Find movies produced by Tobin Armbrust', 'Check which ones feature Miley Cyrus']
Triplets: Tobin Armbrust film.producer.film ['The Resident', 'So Undercover', 'Let Me In', 'Begin Again', 'The Quiet Ones', 'A Walk Among the Tombstones']
Output: ['So Undercover']

Now you need to directly output the entities from [] in Triplets for the following question in list format without other information or notes.
Q: """

# 专用于“CVT 节点扩展出的实体”剪枝：强调上游语境（source entity + source relation）与当前 CVT-out relation。
prune_entity_prompt_cvt = """
Which entities in the following list ([] in Triplets) can be used to answer the question?
Please provide the minimum possible number of entities, strictly adhering to the constraints mentioned in the question.

Important context (CVT expansion):
- The Triplets line is a CVT-expansion: source_entity -> source_relation -> (CVT nodes) -> cvt_out_relation -> [candidates]
- Use the upstream path (source_entity and source_relation) to understand what the candidates represent.

Here is an example:
Q: What was the first novel written by the Harry Potter author?
Subobjectives: ['Identify the Harry Potter author', 'Find their first novel']
Triplets: J.K. Rowling book.author.works_written (CVT nodes) book.written_work.date_written ['1997', '1998', '1999', '2000', '2001']
Output: ['1997']

Now you need to directly output the entities from [] in Triplets for the following question in list format without other information or notes.
Q: """

update_mem_prompt = """Based on the provided information (which may have missing parts and require further retrieval) and your own knowledge, output the currently known information required to achieve the subobjectives.
Here is an example:
Q: Find the person who said "Taste cannot be controlled by law", what did this person die from?
Subobjectives: ['Search the person who said "Taste cannot be controlled by law"', 'Search the cause of death for that person']
Memory: 
Knowledge Triplets: Taste cannot be controlled by law. media_common.quotation.author [Thomas Jefferson]
Output: {
    "1": "Thomas Jefferson said 'Taste cannot be controlled by law'.",
    "2": "It is not mentioned, and I also don't know."
}

Now you need to directly output the results of the following question in JSON format without other information or notes. 
Q: """


answer_depth_prompt = """Please answer the question based on the memory, related knowledge triplets and your knowledge.

Here are two examples:
Q: The artist nominated for The Long Winter lived where?
Memory: {
    "1": "The author of The Long Winter is Laura Ingalls Wilder.",
    "2": "Laura Ingalls Wilder lived in De Smet."
}
Knowledge Triplets: The Long Winter, book.written_work.author, [Laura Ingalls Wilder]
Laura Ingalls Wilder, people.person.places_lived, [Unknown-Entity]
Unknown-Entity, people.place_lived.location, [De Smet]
Output:
{
    "A": {"Sufficient": "Yes", "Answer": "De Smet"},
    "R": "The author of The Long Winter is Laura Ingalls Wilder, who lived in De Smet."
}

Q: Who is the coach of the team owned by Steve Bisciotti?
Memory: {
    "1": "Steve Bisciotti owns Baltimore Ravens.",
    "2": "No triplets provide coach information."
}
Knowledge Triplets: Steve Bisciotti, sports.professional_sports_team.owner_s, [Baltimore Ravens]
Steve Bisciotti, sports.sports_team_owner.teams_owned, [Baltimore Ravens]
Output:
{
    "A": {"Sufficient": "No", "Answer": "Null"},
    "R": "Steve Bisciotti owns Baltimore Ravens, but the coach is not mentioned in the triplets."
}

Now output the results in JSON format (must include "A" and "R"). If triplets explicitly contain the answer, prioritize the triplet over memory.
Q: """

judge_reverse = """Based on the current set of entities to be retrieved and the known information including memory and triplets, is it necessary to add additional entities for answering question?
Here are two examples:
Q: Which of the countries in the Caribbean has the smallest country calling code?
Entities set to be retrieved: ['Anguilla', 'Saint Lucia']
Memory: Caribbean contains Antilles and Saint Lucia
Knowledge Triplets: Caribbean, location.location.contains, ['Antilles', 'Saint Lucia']
Output: 
{
    "Add": "Yes",
    "Reason": "The entities set ignores other countries in Caribbean."
}

Q: The artist nominated for The Long Winter lived where?
Entities set to be retrieved: ['Laura Ingalls Wilder']
Memory: "The author of The Long Winter is Laura Ingalls Wilder."
Knowledge Triplets: The Long Winter, book.written_work.author, [Laura Ingalls Wilder]
Output: 
{
    "Add": "No",
    "Reason": "Now you need to search where Laura Ingalls Wilder lived."
}

Now you need to directly output the results of the following question in the JSON format (must include "Add" and "Reason") without other information or notes.
Q: """


add_ent_prompt = """Please select the fewest necessary entities to be retrieved for answering the Q from Candidate Entities, based on the current known information (Memory), the reason for additional retrieval, and your own knowledge.
Here is an example:
Q: Which of the countries in the Caribbean has the smallest country calling code?
Reason: The entities set ignores other countries in the Caribbean.
Candidate Entities: ['Lesser Antilles', 'Barbados', 'British Virgin Islands', 'Leeward Islands', 'British West Indies', 'Saint Thomas', 'Netherlands Antilles', 'Puerto Rico', 'Saint Kitts and Nevis', 'Saint Lucia', 'Anguilla', ...]
Memory: {
    "1": "The countries in the Caribbean are Antilles and Latin America.",
    "2": "The country calling codes for Antilles and Latin America are not mentioned.",
    "3": "It is not mentioned which country has the smallest country calling code."
}
Output: ['Barbados', 'Saint Lucia', 'Anguilla']

Now you need to directly output the results for the following Q in the list format without other information or notes.
Q: """


cot_prompt = """Please answer the question according to your knowledge step by step. Here is an example:
Q: What state is home to the university that is represented in sports by George Washington Colonials men's basketball?
The output is:
{
    "A": {
        "Known": "Yes",
        "Answer": "Washington, D.C."
    },
    "R": "First, the education institution has a sports team named George Washington Colonials men's basketball in is George Washington University , Second, George Washington University is in Washington D.C."
}

Please directly output the answer in JSON format (must include "A" and "R") without other information or notes.
"""




# CVT节点关系选择提示词(从候选关系中直接选择)
# 更新: 仅使用 Memory 作为上下文（mem 可能包含 further retrieve 指令），指导选择接下来最该探索的 CVT 真实关系。
cvt_relation_selection_prompt = """Given a question, its subobjectives, the current memory (which may include 'further retrieve' guidance), current entities with their relations to CVT nodes, and available CVT relations from these nodes, please select the most relevant relations to explore.

CVT (Compound Value Type) nodes are intermediate nodes in Freebase that connect multiple related facts.
Your task: From all the available CVT relations, select only those that are most relevant to answering the question.

Constraints:
- Do NOT generate new relations - only select from the provided list.
- Output MUST be a Python-style list of relation strings, e.g. ['rel.a', 'rel.b']
- Prefer the minimum number of relations that can support answering the question.

How to use Memory:
- Memory summarizes what is already known and what is still missing.
- If Memory explicitly says what to retrieve next (e.g. "Further retrieve: ..."), prioritize relations that directly satisfy that missing piece.

Example (Memory contains further-retrieve guidance):
Q: Who voiced Darth Vader in Star Wars and had a relationship that ended in 12/2010?
Subobjectives: ['Find who voiced Darth Vader in Star Wars', 'Check if they had a relationship ending in 12/2010']
Memory:
{
  "1": "Darth Vader appears as a character in Star Wars.",
  "2": "We still need: the voice actor(s) who performed Darth Vader.",
  "3": "Further retrieve: after finding the actor, retrieve their relationship end date (12/2010)."
}
Entities with CVT relations:
  - Darth Vader -> film.performance.character (23 CVT nodes found)
Available CVT relations: ['film.performance.actor', 'film.performance.film', 'film.performance.special_performance_type', 'type.object.type']
Output: ['film.performance.actor']
Reasoning: Memory says the missing piece is the voice actor. The CVT relation 'film.performance.actor' directly provides the performer; the others are irrelevant or metadata.

Now select the most relevant relations for the following:
Q: """
