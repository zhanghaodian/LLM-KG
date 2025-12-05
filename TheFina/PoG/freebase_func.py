from SPARQLWrapper import SPARQLWrapper, JSON
from utils import *
import random
from freebase_func import *
from prompt_list import *
import json
import time
import openai
import re
from sentence_transformers import util
from sentence_transformers import SentenceTransformer
import pprint
import numpy as np
SPARQLPATH = "http://localhost:8890/sparql"  #your own IP and port

# pre-defined sparqls
sparql_head_relations = """\nPREFIX ns: <http://rdf.freebase.com/ns/>\nSELECT DISTINCT ?relation\nWHERE {\n  ns:%s ?relation ?x .\n}"""
sparql_tail_relations = """\nPREFIX ns: <http://rdf.freebase.com/ns/>\nSELECT DISTINCT ?relation\nWHERE {\n  ?x ?relation ns:%s .\n}"""
sparql_tail_entities_extract = """PREFIX ns: <http://rdf.freebase.com/ns/>\nSELECT ?tailEntity\nWHERE {\nns:%s ns:%s ?tailEntity .\n}""" 
sparql_head_entities_extract = """PREFIX ns: <http://rdf.freebase.com/ns/>\nSELECT ?tailEntity\nWHERE {\n?tailEntity ns:%s ns:%s  .\n}"""
# 用于快速检查实体数量的SPARQL查询（带LIMIT）
sparql_tail_entities_count = """PREFIX ns: <http://rdf.freebase.com/ns/>\nSELECT ?tailEntity\nWHERE {\nns:%s ns:%s ?tailEntity .\n}\nLIMIT %d"""
sparql_head_entities_count = """PREFIX ns: <http://rdf.freebase.com/ns/>\nSELECT ?tailEntity\nWHERE {\n?tailEntity ns:%s ns:%s  .\n}\nLIMIT %d"""
sparql_id = """PREFIX ns: <http://rdf.freebase.com/ns/>\nSELECT DISTINCT ?tailEntity\nWHERE {\n  {\n    ?entity ns:type.object.name ?tailEntity .\n    FILTER(?entity = ns:%s)\n  }\n  UNION\n  {\n    ?entity <http://www.w3.org/2002/07/owl#sameAs> ?tailEntity .\n    FILTER(?entity = ns:%s)\n  }\n}"""

# def check_end_word(s):
#     words = [" ID", " code", " number", "instance of", "website", "URL", "inception", "image", " rate", " count"]
#     return any(s.endswith(word) for word in words)

def abandon_rels(relation):
    if relation == "type.object.type" or relation == "type.object.name" or relation.startswith("common.") or relation.startswith("freebase.") or "sameAs" in relation:
        return True
    # 过滤会导致实体爆炸的高频关系
    # high_frequency_relations = [
    #     "people.person.gender",           # 性别 - 会返回所有同性别的人
    #     "people.person.nationality",       # 国籍 - 会返回所有同国籍的人
    #     "people.person.ethnicity",         # 种族 - 会返回大量同种族的人
    #     "people.person.profession",        # 职业 - 会返回大量同职业的人
    #     "location.location.contains",      # 地点包含 - 会返回大量地点
    #     "location.location.containedby",   # 被包含 - 会返回大量地点
    # ]
    
    # if relation in high_frequency_relations:
    #     return True
    
    return False

def is_cvt_node(entity_id, entity_name):
    """
    判断一个实体是否是CVT节点
    CVT节点通常满足以下条件：
    1. entity_id以'm.'或'g.'开头
    2. entity_name也以'm.'或'g.'开头（说明没有真实名称，是中介节点）
    
    注: m.开头是传统Freebase CVT节点, g.开头是Google时代的CVT节点
    """
    if (entity_id.startswith("m.") or entity_id.startswith("g.")) and \
       (entity_name.startswith("m.") or entity_name.startswith("g.")):
        return True
    return False


def check_entity_count(entity_id, relation, is_head=True, limit=51):
    """
    快速检查关系连接的实体数量是否超过限制
    返回: (is_valid, count) - is_valid表示是否在限制内，count表示实际查询到的数量
    """
    try:
        if is_head:
            sparql_query = sparql_tail_entities_count % (entity_id, relation, limit)
        else:
            sparql_query = sparql_head_entities_count % (relation, entity_id, limit)
        
        results = execurte_sparql(sparql_query)
        count = len(results)
        
        # 如果查询结果达到limit，说明实际数量>=limit，超过限制
        if count >= limit:
            return False, count
        return True, count
    except Exception as e:
        print(f"Error checking entity count: {e}")
        return True, 0  # 出错时允许继续


def execurte_sparql(sparql_query):
    # print(f"      [SPARQL 开始] 连接到 {SPARQLPATH}...")
    sparql = SPARQLWrapper(SPARQLPATH)
    sparql.setQuery(sparql_query)
    sparql.setReturnFormat(JSON)
    # print(f"      [SPARQL 查询] 执行中...")
    results = sparql.query().convert()
    # print(f"      [SPARQL 结束] 成功返回 {len(results['results']['bindings'])} 条结果")
    # print(results["results"]["bindings"])
    return results["results"]["bindings"]


def replace_relation_prefix(relations):
    return [relation['relation']['value'].replace("http://rdf.freebase.com/ns/","") for relation in relations]

def replace_entities_prefix(entities):
    return [entity['tailEntity']['value'].replace("http://rdf.freebase.com/ns/","") for entity in entities]

def id2entity_name_or_type(entity_id):
    sparql_query = sparql_id % (entity_id, entity_id)
    sparql = SPARQLWrapper(SPARQLPATH)
    sparql.setQuery(sparql_query)
    sparql.setReturnFormat(JSON)
    results = sparql.query().convert()
    if len(results["results"]["bindings"])==0:
        return entity_id
    else:
        return results["results"]["bindings"][0]['tailEntity']['value']
    


def select_relations(string, entity_id, head_relations, tail_relations):
    last_brace_l = string.rfind('[')
    last_brace_r = string.rfind(']')
    
    if last_brace_l < last_brace_r:
        string = string[last_brace_l:last_brace_r+1]

    relations=[]
    rel_list = eval(string.strip())
    for relation in rel_list:
        if relation in head_relations:
            relations.append({"entity": entity_id, "relation": relation, "head": True})
        elif relation in tail_relations:
            relations.append({"entity": entity_id, "relation": relation, "head": False})
    
    if not relations:
        return False, "No relations found"
    return True, relations



def construct_relation_prune_prompt(question, sub_questions, entity_name, total_relations, pre_relation, pre_head, args):
    prompt = extract_relation_prompt + question + '\nSubobjectives: ' + str(sub_questions) + '\nTopic Entity: ' + entity_name
    
    # 添加历史关系信息
    # pre_head != -1 表示不是第一跳，有上一跳的历史关系
    # pre_relation 是单个关系字符串（对应当前实体的上一跳关系）
    if pre_head != -1 and pre_relation and pre_relation != '':
        direction = "forward (as head entity)" if pre_head else "backward (as tail entity)"
        prompt += '\nPrevious Hop Relations: ' + pre_relation + ' (' + direction + ')'
    
    prompt += '\nRelations: '+ '; '.join(total_relations)
    return prompt


def relation_search_prune(entity_id, sub_questions, entity_name, pre_relation, pre_head, question, args, cvt_available_relations=None):
    """
    对实体进行关系搜索和剪枝
    
    如果实体是CVT节点且cvt_available_relations中有该节点的信息,
    直接使用维护好的真实关系,不再查询和LLM剪枝
    """
    # 检查是否是已处理过的CVT节点
    if cvt_available_relations and entity_id in cvt_available_relations:
        # print(f"\n检测到CVT节点 {entity_name}, 直接使用维护好的真实关系")
        cvt_rels = cvt_available_relations[entity_id]
        
        retrieve_relations = []
        for rel in cvt_rels.get('head', []):
            retrieve_relations.append({
                'entity': entity_id,
                'relation': rel,
                'head': True,
                'score': 1.0
            })
        for rel in cvt_rels.get('tail', []):
            retrieve_relations.append({
                'entity': entity_id,
                'relation': rel,
                'head': False,
                'score': 1.0
            })
        
        # print(f"CVT节点 {entity_name} 使用的关系: {[r['relation'] for r in retrieve_relations]}")
        return retrieve_relations, {'total': 0, 'input': 0, 'output': 0}
    
    # 普通实体的处理流程
    sparql_relations_extract_head = sparql_head_relations % (entity_id)
    head_relations = execurte_sparql(sparql_relations_extract_head)
    head_relations = replace_relation_prefix(head_relations)
    
    sparql_relations_extract_tail= sparql_tail_relations % (entity_id)
    tail_relations = execurte_sparql(sparql_relations_extract_tail)
    tail_relations = replace_relation_prefix(tail_relations)

    if args.remove_unnecessary_rel:
        head_relations = [relation for relation in head_relations if not abandon_rels(relation)]
        tail_relations = [relation for relation in tail_relations if not abandon_rels(relation)]
    
    # 避免回溯：如果有上一跳关系，从候选中移除可能导致回溯的关系
    if pre_head == True and pre_relation:
        # 如果上一跳是正向(head)，移除相同的tail关系避免回溯
        if pre_relation in tail_relations:
            tail_relations.remove(pre_relation)
    elif pre_head == False and pre_relation:
        # 如果上一跳是反向(tail)，移除相同的head关系避免回溯
        if pre_relation in head_relations:
            head_relations.remove(pre_relation)
    # pre_head == -1 或 pre_relation为空时不移除任何关系(第一跳)

    head_relations = list(set(head_relations))
    tail_relations = list(set(tail_relations))
    total_relations = head_relations+tail_relations
    total_relations.sort()  # make sure the order in prompt is always equal
    
    # 将上一跳的关系信息传递给提示词构建函数
    prompt = construct_relation_prune_prompt(question, sub_questions, entity_name, total_relations, pre_relation, pre_head, args)

    # print("Relation Prune Prompt:\n", prompt)
    
    result, token_num = run_llm(prompt, args.temperature_exploration, args.max_length, args.opeani_api_keys, args.LLM_type, False, False)
    flag, retrieve_relations = select_relations(result, entity_id, head_relations, tail_relations) 


    # pprint.pprint("Relation Prune result:\n" + str(retrieve_relations))
    if flag:
        return retrieve_relations, token_num
    else:
        return [], token_num # format error or too small max_length
    
    
def entity_search(entity, relation, head=True):
    # print(f"    [进入 entity_search] entity={entity}, relation={relation}, head={head}")
    
    if head:
        tail_entities_extract = sparql_tail_entities_extract% (entity, relation)
        # print(f"    [执行 SPARQL] 正向查询...")
        entities = execurte_sparql(tail_entities_extract)
    else:
        head_entities_extract = sparql_head_entities_extract% (relation, entity)
        # print(f"    [执行 SPARQL] 反向查询...")
        entities = execurte_sparql(head_entities_extract)

    # print(f"    [SPARQL 完成] 返回 {len(entities)} 条结果")
    entity_ids = replace_entities_prefix(entities)
    # print(f"    [退出 entity_search] 返回 {len(entity_ids)} 个实体 ID")
    return entity_ids


def provide_triple(entity_candidates_id, relation):
    entity_candidates = []
    for entity_id in entity_candidates_id:
        if entity_id.startswith("m."):
            entity_name = id2entity_name_or_type(entity_id)
            entity_candidates.append(entity_name)
        else:
            entity_candidates.append(entity_id)

    if len(entity_candidates) <= 1:
        return entity_candidates, entity_candidates_id, []

    ent_id_dict = dict(sorted(zip(entity_candidates, entity_candidates_id)))
    entity_candidates, entity_candidates_id = list(ent_id_dict.keys()), list(ent_id_dict.values())
    return entity_candidates, entity_candidates_id, []

    
def update_history(entity_candidates, ent_rel, entity_candidates_id, total_candidates, total_relations, total_entities_id, total_topic_entities, total_head):
    if len(entity_candidates) == 0:
        entity_candidates.append("[FINISH]")
        entity_candidates_id = ["[FINISH_ID]"]

    candidates_relation = [ent_rel['relation']] * len(entity_candidates)
    topic_entities = [ent_rel['entity']] * len(entity_candidates)
    head_num = [ent_rel['head']] * len(entity_candidates)
    total_candidates.extend(entity_candidates)
    total_relations.extend(candidates_relation)
    total_entities_id.extend(entity_candidates_id)
    total_topic_entities.extend(topic_entities)
    total_head.extend(head_num)
    return total_candidates, total_relations, total_entities_id, total_topic_entities, total_head


def half_stop(question, question_string, subquestions, cluster_chain_of_entities, depth, call_num, all_t, start_time, args):
    print("No new knowledge added during search depth %d, stop searching." % depth)
    print(f"准备调用LLM生成最终答案,基于 {len(cluster_chain_of_entities)} 层推理链...")
    call_num += 1
    answer, token_num = generate_answer(question, subquestions, cluster_chain_of_entities, args)

    for kk in token_num.keys():
        all_t[kk] += token_num[kk]

    print(f"✅ 生成答案完成,准备保存到jsonl文件...")
    save_2_jsonl(question, question_string, answer, cluster_chain_of_entities, call_num, all_t, start_time, file_name=args.dataset+'_'+args.LLM_type+'_'+'1205')
    print(f"✅ 结果已保存到 PoG_{args.dataset}_{args.LLM_type}_1202error.jsonl")


def generate_answer(question, subquestions, cluster_chain_of_entities, args): 
    prompt = answer_prompt + question 
    chain_prompt = '\n'.join([', '.join([str(x) for x in chain]) for sublist in cluster_chain_of_entities for chain in sublist])
    prompt += "\nKnowledge Triplets: " + chain_prompt
    result, token_num = run_llm(prompt, args.temperature_reasoning, args.max_length, args.opeani_api_keys, args.LLM_type, False)
    return result, token_num


def if_topic_non_retrieve(string):
    try:
        float(string)
        return True
    except ValueError:
        return False
    
def is_all_digits(lst):
    for s in lst:
        if not s.isdigit():
            return False
    return True


def process_cvt_nodes(question, sub_questions, cvt_nodes_info, entid_name, name_entid, args, model):
    """
    处理CVT节点：
    1. 收集所有CVT节点的所有关系
    2. 一次性调用LLM让其从所有关系中选择最相关的
    3. 根据选中的关系过滤CVT节点,只保留包含这些关系的CVT节点
    
    Args:
        question: 原始问题
        sub_questions: 子问题列表
        cvt_nodes_info: CVT节点信息列表，每项包含 (source_entity_id, relation, cvt_node_id, is_head)
        entid_name: 实体ID到名称的映射
        name_entid: 名称到实体ID的映射
        args: 参数配置
        model: sentence-transformers模型 (实际不再使用)
    
    Returns:
        retained_cvt_nodes: 保留的CVT节点列表 [(source_entity_id, relation, cvt_node_id, is_head)]
        cvt_available_relations: CVT节点的可用关系 {cvt_node_id: {'head': [...], 'tail': [...], 'source_entity': source_id}}
        cur_call_time: LLM调用次数
        cur_token: token使用情况
    """
    cur_call_time = 0
    cur_token = {'total': 0, 'input': 0, 'output': 0}
    retained_cvt_nodes = []
    cvt_available_relations = {}
    
    print(f"\n{'='*80}")
    print(f"开始处理 {len(cvt_nodes_info)} 个CVT节点")
    print(f"{'='*80}\n")
    
    # ===== 步骤1: 收集所有CVT节点的所有关系 =====
    cvt_relations_map = {}  # {cvt_node_id: {'head': [...], 'tail': [...], 'source_info': (...)}}
    all_relations_set = set()  # 所有唯一的关系
    source_relation_pairs = set()  # 收集所有(源实体,关系)组合,用于LLM prompt
    
    print("步骤1: 收集所有CVT节点的关系...")
    for source_entity_id, relation, cvt_node_id, is_head in cvt_nodes_info:
        source_entity_name = entid_name.get(source_entity_id, source_entity_id)
        cvt_node_name = entid_name.get(cvt_node_id, cvt_node_id)
        
        # 记录(源实体,关系)对
        source_relation_pairs.add((source_entity_name, relation))
        
        # print(f"  查询CVT节点: {source_entity_name} -> {relation} -> {cvt_node_name}")
        
        # 查询CVT节点的所有关系
        sparql_relations_extract_head = sparql_head_relations % (cvt_node_id)
        head_relations = execurte_sparql(sparql_relations_extract_head)
        head_relations = replace_relation_prefix(head_relations)
        
        sparql_relations_extract_tail = sparql_tail_relations % (cvt_node_id)
        tail_relations = execurte_sparql(sparql_relations_extract_tail)
        tail_relations = replace_relation_prefix(tail_relations)
        
        # 移除不必要的关系
        if args.remove_unnecessary_rel:
            head_relations = [r for r in head_relations if not abandon_rels(r)]
            tail_relations = [r for r in tail_relations if not abandon_rels(r)]
        
        # 移除回溯关系（避免返回到源实体）
        if is_head and relation in tail_relations:
            tail_relations.remove(relation)
        elif not is_head and relation in head_relations:
            head_relations.remove(relation)
        
        # 存储该CVT节点的关系
        cvt_relations_map[cvt_node_id] = {
            'head': head_relations,
            'tail': tail_relations,
            'source_info': (source_entity_id, relation, is_head)
        }
        
        # 添加到全局关系集合
        all_relations_set.update(head_relations)
        all_relations_set.update(tail_relations)
        
        # print(f"    head关系: {len(head_relations)}, tail关系: {len(tail_relations)}")
    
    all_relations = sorted(list(all_relations_set))  # 排序保证一致性
    print(f"\n所有CVT节点共有 {len(all_relations)} 个唯一关系")
    print(f"涉及的(源实体,关系)组合: {len(source_relation_pairs)} 组")
    for entity_name, rel in sorted(source_relation_pairs):
        print(f"  - {entity_name} -> {rel}")
    
    if not all_relations:
        print("没有有效关系,返回空结果")
        return [], {}, cur_call_time, cur_token
    
    # ===== 步骤2: 一次性调用LLM从所有关系中选择最相关的 =====
    print(f"\n步骤2: 调用LLM从 {len(all_relations)} 个关系中选择最相关的...")
    
    # 构建prompt - 匹配新的提示词格式
    prompt = cvt_relation_selection_prompt + question
    prompt += '\nSubobjectives: ' + str(sub_questions)
    
    # 展示所有源实体和关系的组合，并统计CVT节点数量
    prompt += '\nEntities with CVT relations:'
    # 统计每个(entity, relation)组合的CVT节点数量
    entity_relation_counts = {}
    for source_entity_id, relation, cvt_node_id, is_head in cvt_nodes_info:
        key = (source_entity_id, relation)
        entity_relation_counts[key] = entity_relation_counts.get(key, 0) + 1
    
    for (entity_id, rel), count in sorted(entity_relation_counts.items(), key=lambda x: entid_name.get(x[0][0], x[0][0])):
        entity_name = entid_name.get(entity_id, entity_id)
        prompt += f'\n  - {entity_name} -> {rel} ({count} CVT node{"s" if count > 1 else ""} found)'
    
    prompt += '\nAvailable CVT relations: ' + str(all_relations)
    prompt += '\nOutput: '
    
    # print(f"LLM Prompt:\n{prompt}\n")
    
    cur_call_time += 1
    result, token_num = run_llm(prompt, args.temperature_exploration, args.max_length, 
                                 args.opeani_api_keys, args.LLM_type, False, False)
    for kk in token_num.keys():
        cur_token[kk] += token_num[kk]
    
    # 解析LLM输出
    try:
        last_brace_l = result.rfind('[')
        last_brace_r = result.rfind(']')
        
        if last_brace_l < last_brace_r:
            result = result[last_brace_l:last_brace_r+1]
        
        selected_relations = eval(result.strip())
        if not isinstance(selected_relations, list):
            selected_relations = []
        
        # 只保留实际存在于all_relations中的关系
        selected_relations = [r for r in selected_relations if r in all_relations]
        
    except Exception as e:
        print(f"Failed to parse LLM result: {result}")
        print(f"Error: {e}")
        # 默认保留前5个关系
        selected_relations = all_relations[:5]
    
    if not selected_relations:
        # print("  警告: LLM未选择任何关系，使用默认策略保留前5个关系")
        selected_relations = all_relations[:5]
    
    print(f"\n最终选择的关系 ({len(selected_relations)}): {selected_relations}")
    
    # ===== 步骤3: 根据选中的关系过滤CVT节点 =====
    print(f"\n步骤3: 根据选中的关系过滤CVT节点...")
    for cvt_node_id, cvt_info in cvt_relations_map.items():
        cvt_node_name = entid_name.get(cvt_node_id, cvt_node_id)
        source_entity_id, relation, is_head = cvt_info['source_info']
        
        # 只保留这个CVT拥有且被选中的关系
        available_head = [r for r in selected_relations if r in cvt_info['head']]
        available_tail = [r for r in selected_relations if r in cvt_info['tail']]
        
        if available_head or available_tail:
            cvt_available_relations[cvt_node_id] = {
                'head': available_head,
                'tail': available_tail,
                'source_entity': source_entity_id  # 记录CVT节点的源实体，用于防止回指
            }
            retained_cvt_nodes.append((source_entity_id, relation, cvt_node_id, is_head))
            # print(f"  ✓ 保留CVT节点 {cvt_node_name}")
            # print(f"    可用关系: head={len(available_head)}, tail={len(available_tail)}")
        # else:
        #     print(f"  ✗ 丢弃CVT节点 {cvt_node_name} (没有选中的关系)")
    
    print(f"\n{'='*80}")
    print(f"CVT处理完成: 保留 {len(retained_cvt_nodes)}/{len(cvt_nodes_info)} 个节点")
    print(f"LLM调用: {cur_call_time} 次")
    print(f"{'='*80}\n")
    
    return retained_cvt_nodes, cvt_available_relations, cur_call_time, cur_token


# def entity_condition_prune(question, total_entities_id, total_relations, total_candidates, total_topic_entities, total_head, ent_rel_ent_dict, entid_name, name_entid, args, model, sub_questions=None, processed_cvt_nodes=None):
#     """
#     实体条件剪枝函数
    
#     Args:
#         ...
#         processed_cvt_nodes: 已处理过的CVT节点ID集合,避免重复处理
#     """
#     cur_call_time = 0
#     cur_token = {'total': 0, 'input': 0, 'output': 0}

#     new_ent_rel_ent_dict = {}
#     no_prune = ['time', 'number', 'date']
#     filter_entities_id, filter_tops, filter_relations, filter_candidates, filter_head = [], [], [], [], []
    
#     # 初始化已处理CVT节点集合
#     if processed_cvt_nodes is None:
#         processed_cvt_nodes = set()
    
#     # 分离CVT节点和普通实体
#     cvt_nodes_info = []  # 存储 (source_entity_id, relation, cvt_node_id, is_head)
#     normal_ent_rel_ent_dict = {}  # 存储非CVT节点的实体
#     skipped_cvt_count = 0  # 跳过的CVT节点数量
    
#     for topic_e, h_t_dict in sorted(ent_rel_ent_dict.items()):
#         for h_t, r_e_dict in sorted(h_t_dict.items()):
#             for rela, e_list in sorted(r_e_dict.items()):
#                 # 分离CVT节点和普通实体
#                 cvt_entities = []
#                 normal_entities = []
                
#                 for ent_id in e_list:
#                     ent_name = entid_name.get(ent_id, ent_id)
#                     if is_cvt_node(ent_id, ent_name):
#                         # 检查是否已处理过
#                         if ent_id in processed_cvt_nodes:
#                             skipped_cvt_count += 1
#                             # print(f"  ⊗ 跳过已处理CVT节点: {ent_name}")
#                             continue
#                         cvt_entities.append(ent_id)
#                         # 记录CVT节点信息
#                         is_head = (h_t == 'head')
#                         cvt_nodes_info.append((topic_e, rela, ent_id, is_head))
#                     else:
#                         normal_entities.append(ent_id)
                
#                 # 将普通实体存储到normal_ent_rel_ent_dict
#                 if normal_entities:
#                     if topic_e not in normal_ent_rel_ent_dict:
#                         normal_ent_rel_ent_dict[topic_e] = {}
#                     if h_t not in normal_ent_rel_ent_dict[topic_e]:
#                         normal_ent_rel_ent_dict[topic_e][h_t] = {}
#                     normal_ent_rel_ent_dict[topic_e][h_t][rela] = normal_entities
    
#     # if skipped_cvt_count > 0:
#     #     print(f"\n⊗ 跳过 {skipped_cvt_count} 个已处理的CVT节点,避免重复探索")
    
#     print(f"\n识别到 {len(cvt_nodes_info)} 个新CVT节点, {sum(len(r_e_dict[rela]) for h_t_dict in normal_ent_rel_ent_dict.values() for r_e_dict in h_t_dict.values() for rela in r_e_dict)} 个普通实体")
    
#     # 处理CVT节点
#     cvt_available_relations = {}  # 维护CVT节点的可用真实关系
#     if cvt_nodes_info and sub_questions:
#         print("\n开始单独处理CVT节点...")
#         retained_cvt_nodes, cvt_available_relations, cvt_call_time, cvt_token = process_cvt_nodes(
#             question, sub_questions, cvt_nodes_info, entid_name, name_entid, args, model
#         )
#         cur_call_time += cvt_call_time
#         for kk in cvt_token.keys():
#             cur_token[kk] += cvt_token[kk]
        
#         # 将本次处理的CVT节点添加到已处理集合
#         for source_entity_id, relation, cvt_node_id, is_head in retained_cvt_nodes:
#             processed_cvt_nodes.add(cvt_node_id)
        
#         print(f"\n已处理CVT节点总数: {len(processed_cvt_nodes)}")
        
#         # 将保留的CVT节点本身添加到new_ent_rel_ent_dict(作为下一跳的候选实体)
#         for source_entity_id, relation, cvt_node_id, is_head in retained_cvt_nodes:
#             # 将CVT节点添加到源实体的关系字典中
#             if source_entity_id not in new_ent_rel_ent_dict:
#                 new_ent_rel_ent_dict[source_entity_id] = {}
            
#             h_t = 'head' if is_head else 'tail'
#             if h_t not in new_ent_rel_ent_dict[source_entity_id]:
#                 new_ent_rel_ent_dict[source_entity_id][h_t] = {}
            
#             if relation not in new_ent_rel_ent_dict[source_entity_id][h_t]:
#                 new_ent_rel_ent_dict[source_entity_id][h_t][relation] = []
            
#             if cvt_node_id not in new_ent_rel_ent_dict[source_entity_id][h_t][relation]:
#                 new_ent_rel_ent_dict[source_entity_id][h_t][relation].append(cvt_node_id)
            
#             # 添加到filter列表（用于后续探索）
#             cvt_node_name = entid_name.get(cvt_node_id, cvt_node_id)
#             filter_tops.append(entid_name[source_entity_id])
#             filter_relations.append(relation)
#             filter_candidates.append(cvt_node_name)
#             filter_entities_id.append(cvt_node_id)
#             filter_head.append(is_head)
    
#     # 处理普通实体（使用原有的实体相似度剪支逻辑）
#     print("\n开始处理普通实体...")
#     for topic_e, h_t_dict in sorted(normal_ent_rel_ent_dict.items()):
#         for h_t, r_e_dict in sorted(h_t_dict.items()):
#             for rela, e_list in sorted(r_e_dict.items()):
#                 if is_all_digits(e_list) or rela in no_prune or len(e_list) <= 1:
#                     sorted_e_list = [entid_name[e_id] for e_id in sorted(e_list)]
#                     select_ent = sorted_e_list
#                 else:
#                     if all(entid_name[item].startswith('m.') for item in e_list) and len(e_list) > 10:
#                         e_list = random.sample(e_list, 10)

#                     if len(e_list) > 70:
#                         sorted_e_list = [entid_name[e_id] for e_id in e_list]
#                         topn_entities, topn_scores = retrieve_top_docs(question, sorted_e_list, model, 70)
#                         e_list = [name_entid[e_n] for e_n in topn_entities]

#                         # print('sentence:', topn_entities)

#                     prompt = prune_entity_prompt + question +'\nTriples: '
#                     sorted_e_list = [entid_name[e_id] for e_id in sorted(e_list)]
#                     prompt += entid_name[topic_e] + ' ' + rela + ' ' + str(sorted_e_list)

#                     cur_call_time += 1
#                     result, token_num = run_llm(prompt, args.temperature_reasoning, args.max_length, args.opeani_api_keys, args.LLM_type, False, False)
#                     for kk in token_num.keys():
#                         cur_token[kk] += token_num[kk]

#                     last_brace_l = result.rfind('[')
#                     last_brace_r = result.rfind(']')
                    
#                     if last_brace_l < last_brace_r:
#                         result = result[last_brace_l:last_brace_r+1]
                    
#                     try:
#                         result = eval(result.strip())
#                     except:
#                         result = result.strip().strip("[").strip("]").split(', ')
#                         result = [x.strip("'") for x in result]

#                     select_ent = sorted(result)
#                     select_ent = [x for x in select_ent if x in sorted_e_list]

#                 if len(select_ent) == 0 or all(x == '' for x in select_ent):
#                     continue

#                 if topic_e not in new_ent_rel_ent_dict.keys():
#                     new_ent_rel_ent_dict[topic_e] = {}
#                 if h_t not in new_ent_rel_ent_dict[topic_e].keys():
#                     new_ent_rel_ent_dict[topic_e][h_t] = {}
#                 if rela not in new_ent_rel_ent_dict[topic_e][h_t].keys():
#                     new_ent_rel_ent_dict[topic_e][h_t][rela] = []
                
#                 for ent in select_ent:
#                     if ent in sorted_e_list:
#                         new_ent_rel_ent_dict[topic_e][h_t][rela].append(name_entid[ent])
#                         filter_tops.append(entid_name[topic_e])
#                         filter_relations.append(rela)
#                         filter_candidates.append(ent)
#                         filter_entities_id.append(name_entid[ent])
#                         if h_t == 'head':
#                             filter_head.append(True)
#                         else:
#                             filter_head.append(False)


#     if len(filter_entities_id) == 0:
#         return False, [], [], [], [], new_ent_rel_ent_dict, {}, processed_cvt_nodes, cur_call_time, cur_token


#     cluster_chain_of_entities = [[(filter_tops[i], filter_relations[i], filter_candidates[i]) for i in range(len(filter_candidates))]]
#     return True, cluster_chain_of_entities, filter_entities_id, filter_relations, filter_head, new_ent_rel_ent_dict, cvt_available_relations, processed_cvt_nodes, cur_call_time, cur_token


def entity_condition_prune(question, total_entities_id, total_relations, total_candidates, total_topic_entities, total_head, ent_rel_ent_dict, entid_name, name_entid, args, model, sub_questions=None, processed_cvt_nodes=None, abandoned_relations=None):
    """
    实体条件剪枝函数
    
    Args:
        ...
        processed_cvt_nodes: 已处理过的CVT节点ID集合,避免重复处理
        abandoned_relations: 被放弃的关系集合(因CVT节点数量>70),格式: {(entity_id, relation, is_head)}
    """
    print(f"\n>>> [进入 entity_condition_prune]")
    print(f"    输入参数统计:")
    print(f"    - total_entities_id: {len(total_entities_id)} 个")
    print(f"    - total_relations: {len(total_relations)} 个")
    print(f"    - total_candidates: {len(total_candidates)} 个")
    print(f"    - ent_rel_ent_dict 实体数: {len(ent_rel_ent_dict)}")
    
    cur_call_time = 0
    cur_token = {'total': 0, 'input': 0, 'output': 0}

    new_ent_rel_ent_dict = {}
    no_prune = ['time', 'number', 'date']
    # 定义无关关系黑名单(这些关系通常与问题无关,直接过滤)
    irrelevant_relations = [
        'base.schemastaging.',  # schema相关的元数据
        'type.object.type',      # 类型信息
        'common.topic.description',  # 描述信息
        'type.object.name',      # 对象名称
        'kg.',                   # knowledge graph元数据
        'freebase.',             # freebase元数据
    ]
    filter_entities_id, filter_tops, filter_relations, filter_candidates, filter_head = [], [], [], [], []
    
    # 初始化已处理CVT节点集合
    if processed_cvt_nodes is None:
        processed_cvt_nodes = set()
    
    # 初始化被放弃关系集合
    if abandoned_relations is None:
        abandoned_relations = set()
    
    # 分离CVT节点和普通实体
    print(f"\n  [步骤1] 分离CVT节点和普通实体...")
    cvt_nodes_info = []  # 存储 (source_entity_id, relation, cvt_node_id, is_head)
    normal_ent_rel_ent_dict = {}  # 存储非CVT节点的实体
    skipped_cvt_count = 0  # 跳过的CVT节点数量
    abandoned_cvt_relations = 0  # 因CVT节点过多而放弃的关系数量
    
    for topic_e, h_t_dict in sorted(ent_rel_ent_dict.items()):
        for h_t, r_e_dict in sorted(h_t_dict.items()):
            for rela, e_list in sorted(r_e_dict.items()):
                # 分离CVT节点和普通实体
                cvt_entities = []
                normal_entities = []
                
                for ent_id in e_list:
                    ent_name = entid_name.get(ent_id, ent_id)
                    if is_cvt_node(ent_id, ent_name):
                        # 检查是否已处理过
                        if ent_id in processed_cvt_nodes:
                            skipped_cvt_count += 1
                            # print(f"  ⊗ 跳过已处理CVT节点: {ent_name}")
                            continue
                        cvt_entities.append(ent_id)
                    else:
                        normal_entities.append(ent_id)
                
                # 检查CVT节点数量,超过70个则完全放弃该关系
                if len(cvt_entities) > 70:
                    abandoned_cvt_relations += 1
                    print(f"⚠️  放弃关系 '{rela}': CVT节点过多 ({len(cvt_entities)} > 70), 来源实体: {entid_name.get(topic_e, topic_e)}")
                    cvt_entities = []  # 清空,不处理这些CVT节点
                
                # 记录CVT节点信息(仅当数量<=70时)
                if cvt_entities:
                    is_head = (h_t == 'head')
                    for ent_id in cvt_entities:
                        cvt_nodes_info.append((topic_e, rela, ent_id, is_head))
                
                # 将普通实体存储到normal_ent_rel_ent_dict
                if normal_entities:
                    if topic_e not in normal_ent_rel_ent_dict:
                        normal_ent_rel_ent_dict[topic_e] = {}
                    if h_t not in normal_ent_rel_ent_dict[topic_e]:
                        normal_ent_rel_ent_dict[topic_e][h_t] = {}
                    normal_ent_rel_ent_dict[topic_e][h_t][rela] = normal_entities
    
    # if skipped_cvt_count > 0:
    #     print(f"\n⊗ 跳过 {skipped_cvt_count} 个已处理的CVT节点,避免重复探索")
    if abandoned_cvt_relations > 0:
        print(f"\n⚠️  放弃 {abandoned_cvt_relations} 个关系(CVT节点数量>70),避免处理过多无用信息")
    
    print(f"\n识别到 {len(cvt_nodes_info)} 个新CVT节点, {sum(len(r_e_dict[rela]) for h_t_dict in normal_ent_rel_ent_dict.values() for r_e_dict in h_t_dict.values() for rela in r_e_dict)} 个普通实体")
    
    # 处理CVT节点
    cvt_available_relations = {}  # 维护CVT节点的可用真实关系
    if cvt_nodes_info and sub_questions:
        print("\n开始单独处理CVT节点...")
        retained_cvt_nodes, cvt_available_relations, cvt_call_time, cvt_token = process_cvt_nodes(
            question, sub_questions, cvt_nodes_info, entid_name, name_entid, args, model
        )
        cur_call_time += cvt_call_time
        for kk in cvt_token.keys():
            cur_token[kk] += cvt_token[kk]
        
        # 将本次处理的CVT节点添加到已处理集合
        for source_entity_id, relation, cvt_node_id, is_head in retained_cvt_nodes:
            processed_cvt_nodes.add(cvt_node_id)
        
        print(f"\n已处理CVT节点总数: {len(processed_cvt_nodes)}")
        
        # 将保留的CVT节点本身添加到new_ent_rel_ent_dict(作为下一跳的候选实体)
        for source_entity_id, relation, cvt_node_id, is_head in retained_cvt_nodes:
            # 将CVT节点添加到源实体的关系字典中
            if source_entity_id not in new_ent_rel_ent_dict:
                new_ent_rel_ent_dict[source_entity_id] = {}
            
            h_t = 'head' if is_head else 'tail'
            if h_t not in new_ent_rel_ent_dict[source_entity_id]:
                new_ent_rel_ent_dict[source_entity_id][h_t] = {}
            
            if relation not in new_ent_rel_ent_dict[source_entity_id][h_t]:
                new_ent_rel_ent_dict[source_entity_id][h_t][relation] = []
            
            if cvt_node_id not in new_ent_rel_ent_dict[source_entity_id][h_t][relation]:
                new_ent_rel_ent_dict[source_entity_id][h_t][relation].append(cvt_node_id)
            
            # 添加到filter列表（用于后续探索）
            cvt_node_name = entid_name.get(cvt_node_id, cvt_node_id)
            filter_tops.append(entid_name[source_entity_id])
            filter_relations.append(relation)
            filter_candidates.append(cvt_node_name)
            filter_entities_id.append(cvt_node_id)
            filter_head.append(is_head)
    
    # 处理普通实体（使用原有的实体相似度剪支逻辑）
    print("\n开始进行实体剪支阶段...")
    filtered_irrelevant_count = 0  # 统计过滤的无关关系数量
    
    # 构建CVT节点的上游映射: cvt_node_id -> (source_entity_id, source_relation)
    cvt_upstream_map = {}
    if cvt_nodes_info:
        for source_entity_id, relation, cvt_node_id, is_head in retained_cvt_nodes:
            cvt_upstream_map[cvt_node_id] = (source_entity_id, relation)
    
    # ===== 步骤1: 识别并合并来自CVT节点的相同关系实体 =====
    # 目标: 将多个CVT节点通过相同关系扩展出的实体合并,统一剪支,避免实体爆炸
    cvt_relation_entities = {}  # {(h_t, relation): {cvt_node_id: [entity_ids]}}
    non_cvt_entities = {}  # 非CVT来源的实体,保持原有结构
    
    for topic_e, h_t_dict in sorted(normal_ent_rel_ent_dict.items()):
        # 检查topic_e是否是CVT节点
        topic_e_name = entid_name.get(topic_e, topic_e)
        is_topic_cvt = is_cvt_node(topic_e, topic_e_name)
        
        for h_t, r_e_dict in sorted(h_t_dict.items()):
            for rela, e_list in sorted(r_e_dict.items()):
                if is_topic_cvt:
                    # 这是CVT节点扩展出的实体,按(h_t, relation)分组
                    key = (h_t, rela)
                    if key not in cvt_relation_entities:
                        cvt_relation_entities[key] = {}
                    cvt_relation_entities[key][topic_e] = e_list
                else:
                    # 非CVT来源,保持原结构
                    if topic_e not in non_cvt_entities:
                        non_cvt_entities[topic_e] = {}
                    if h_t not in non_cvt_entities[topic_e]:
                        non_cvt_entities[topic_e][h_t] = {}
                    non_cvt_entities[topic_e][h_t][rela] = e_list
    
    # ===== 步骤2: 处理CVT节点产生的实体(合并后剪支) =====
    if cvt_relation_entities:
        print(f"\n检测到 {len(cvt_relation_entities)} 组CVT关系需要合并剪支")
    
    cvt_pruned_entities = {}  # 剪支后的CVT实体: {cvt_node_id: {h_t: {rela: [entity_ids]}}}
    
    for (h_t, rela), cvt_dict in sorted(cvt_relation_entities.items()):
        # 检查关系是否在黑名单中
        is_irrelevant = any(rela.startswith(prefix) for prefix in irrelevant_relations)
        if is_irrelevant:
            filtered_irrelevant_count += len(cvt_dict)
            print(f"  🚫 过滤无关关系: {rela} (来自 {len(cvt_dict)} 个CVT节点)")
            continue
        
        # 合并所有CVT节点在这个关系下的实体
        all_entities = []
        for cvt_node_id, entities in cvt_dict.items():
            all_entities.extend(entities)
        
        # 去重
        all_entities = list(set(all_entities))
        
        print(f"  📦 合并关系 '{rela}' (方向:{h_t}): {len(cvt_dict)} 个CVT节点 -> {len(all_entities)} 个唯一实体")
        
        # 剪支逻辑
        if is_all_digits(all_entities) or rela in no_prune or len(all_entities) <= 1:
            sorted_e_list = [entid_name[e_id] for e_id in sorted(all_entities)]
            select_ent_names = sorted_e_list
        else:
            if all(entid_name[item].startswith('m.') for item in all_entities) and len(all_entities) > 10:
                all_entities = random.sample(all_entities, 10)
            
            if len(all_entities) > 70:
                sorted_e_list = [entid_name[e_id] for e_id in all_entities]
                start_time = time.time()
                topn_entities, topn_scores = retrieve_top_docs(question, sorted_e_list, model, 70)
                end_time = time.time()
                print(f"Retrieval time for CVT merged entities: {end_time - start_time:.2f} seconds")
                all_entities = [name_entid[e_n] for e_n in topn_entities]
            
            # 构建prompt - 包含CVT节点的上游信息以帮助LLM理解
            prompt = prune_entity_prompt + question
            if sub_questions:
                prompt += '\nSubobjectives: ' + str(sub_questions)
            prompt += '\nTriplets: '
            sorted_e_list = [entid_name[e_id] for e_id in sorted(all_entities)]
            
            # 获取一个CVT节点的上游信息作为示例
            sample_cvt_id = next(iter(cvt_dict.keys()))
            if sample_cvt_id in cvt_upstream_map:
                source_entity_id, source_relation = cvt_upstream_map[sample_cvt_id]
                source_entity_name = entid_name.get(source_entity_id, source_entity_id)
                prompt += f'{source_entity_name} {source_relation} (CVT nodes) {rela} ' + str(sorted_e_list)
            else:
                # 如果找不到上游信息,使用简化格式
                prompt += f'CVT nodes {rela} ' + str(sorted_e_list)
            
            cur_call_time += 1
            result, token_num = run_llm(prompt, args.temperature_reasoning, args.max_length, args.opeani_api_keys, args.LLM_type, False, False)
            for kk in token_num.keys():
                cur_token[kk] += token_num[kk]
            
            last_brace_l = result.rfind('[')
            last_brace_r = result.rfind(']')
            
            if last_brace_l < last_brace_r:
                result = result[last_brace_l:last_brace_r+1]
            
            try:
                result = eval(result.strip())
            except:
                result = result.strip().strip("[").strip("]").split(', ')
                result = [x.strip("'") for x in result]
            
            select_ent_names = sorted(result)
            select_ent_names = [x for x in select_ent_names if x in sorted_e_list]
        
        # 将剪支后的实体分配回各个CVT节点
        if len(select_ent_names) == 0:
            continue
        
        select_ent_ids = [name_entid[name] for name in select_ent_names if name in name_entid]
        
        for cvt_node_id in cvt_dict.keys():
            if cvt_node_id not in cvt_pruned_entities:
                cvt_pruned_entities[cvt_node_id] = {}
            if h_t not in cvt_pruned_entities[cvt_node_id]:
                cvt_pruned_entities[cvt_node_id][h_t] = {}
            
            # 只保留该CVT节点原本拥有的实体中被选中的那些
            original_entities = set(cvt_dict[cvt_node_id])
            pruned_for_this_cvt = [eid for eid in select_ent_ids if eid in original_entities]
            
            if pruned_for_this_cvt:
                cvt_pruned_entities[cvt_node_id][h_t][rela] = pruned_for_this_cvt
    
    # ===== 步骤3: 处理非CVT来源的普通实体(原有逻辑) =====
    for topic_e, h_t_dict in sorted(non_cvt_entities.items()):
        for h_t, r_e_dict in sorted(h_t_dict.items()):
            for rela, e_list in sorted(r_e_dict.items()):
                # 检查关系是否在黑名单中
                is_irrelevant = any(rela.startswith(prefix) for prefix in irrelevant_relations)
                if is_irrelevant:
                    filtered_irrelevant_count += 1
                    print(f"  🚫 过滤无关关系: {rela} (来自: {entid_name.get(topic_e, topic_e)})")
                    continue
                
                if is_all_digits(e_list) or rela in no_prune or len(e_list) <= 1:
                    sorted_e_list = [entid_name[e_id] for e_id in sorted(e_list)]
                    select_ent = sorted_e_list
                else:
                    if all(entid_name[item].startswith('m.') for item in e_list) and len(e_list) > 10:
                        e_list = random.sample(e_list, 10)

                    if len(e_list) > 70:
                        print("实体数量过多，进行检索式剪支...")
                        sorted_e_list = [entid_name[e_id] for e_id in e_list]
                        start_time = time.time()
                        topn_entities, topn_scores = retrieve_top_docs(question, sorted_e_list, model, 70)
                        end_time = time.time()
                        print(f"普通实体剪支耗费时间: {end_time - start_time:.2f} seconds")
                        e_list = [name_entid[e_n] for e_n in topn_entities]
                        
                        # print('sentence:', topn_entities)

                    prompt = prune_entity_prompt + question
                    if sub_questions:
                        prompt += '\nSubobjectives: ' + str(sub_questions)
                    prompt += '\nTriplets: '
                    sorted_e_list = [entid_name[e_id] for e_id in sorted(e_list)]
                    prompt += entid_name[topic_e] + ' ' + rela + ' ' + str(sorted_e_list)

                    cur_call_time += 1
                    result, token_num = run_llm(prompt, args.temperature_reasoning, args.max_length, args.opeani_api_keys, args.LLM_type, False, False)
                    for kk in token_num.keys():
                        cur_token[kk] += token_num[kk]

                    last_brace_l = result.rfind('[')
                    last_brace_r = result.rfind(']')
                    
                    if last_brace_l < last_brace_r:
                        result = result[last_brace_l:last_brace_r+1]
                    
                    try:
                        result = eval(result.strip())
                    except:
                        result = result.strip().strip("[").strip("]").split(', ')
                        result = [x.strip("'") for x in result]

                    select_ent = sorted(result)
                    select_ent = [x for x in select_ent if x in sorted_e_list]

                if len(select_ent) == 0 or all(x == '' for x in select_ent):
                    continue

                if topic_e not in new_ent_rel_ent_dict.keys():
                    new_ent_rel_ent_dict[topic_e] = {}
                if h_t not in new_ent_rel_ent_dict[topic_e].keys():
                    new_ent_rel_ent_dict[topic_e][h_t] = {}
                if rela not in new_ent_rel_ent_dict[topic_e][h_t].keys():
                    new_ent_rel_ent_dict[topic_e][h_t][rela] = []
                
                for ent in select_ent:
                    if ent in sorted_e_list:
                        new_ent_rel_ent_dict[topic_e][h_t][rela].append(name_entid[ent])
                        filter_tops.append(entid_name[topic_e])
                        filter_relations.append(rela)
                        filter_candidates.append(ent)
                        filter_entities_id.append(name_entid[ent])
                        if h_t == 'head':
                            filter_head.append(True)
                        else:
                            filter_head.append(False)

    # ===== 步骤4: 合并CVT剪支结果到new_ent_rel_ent_dict和filter列表 =====
    for cvt_node_id, h_t_dict in sorted(cvt_pruned_entities.items()):
        for h_t, r_e_dict in sorted(h_t_dict.items()):
            for rela, e_list in sorted(r_e_dict.items()):
                if cvt_node_id not in new_ent_rel_ent_dict:
                    new_ent_rel_ent_dict[cvt_node_id] = {}
                if h_t not in new_ent_rel_ent_dict[cvt_node_id]:
                    new_ent_rel_ent_dict[cvt_node_id][h_t] = {}
                if rela not in new_ent_rel_ent_dict[cvt_node_id][h_t]:
                    new_ent_rel_ent_dict[cvt_node_id][h_t][rela] = []
                
                for ent_id in e_list:
                    ent_name = entid_name.get(ent_id, ent_id)
                    new_ent_rel_ent_dict[cvt_node_id][h_t][rela].append(ent_id)
                    filter_tops.append(entid_name.get(cvt_node_id, cvt_node_id))
                    filter_relations.append(rela)
                    filter_candidates.append(ent_name)
                    filter_entities_id.append(ent_id)
                    if h_t == 'head':
                        filter_head.append(True)
                    else:
                        filter_head.append(False)

    if filtered_irrelevant_count > 0:
        print(f"\n🚫 总共过滤 {filtered_irrelevant_count} 个无关关系")

    if len(filter_entities_id) == 0:
        return False, [], [], [], [], new_ent_rel_ent_dict, {}, processed_cvt_nodes, abandoned_relations, cur_call_time, cur_token


    cluster_chain_of_entities = [[(filter_tops[i], filter_relations[i], filter_candidates[i]) for i in range(len(filter_candidates))]]
    return True, cluster_chain_of_entities, filter_entities_id, filter_relations, filter_head, new_ent_rel_ent_dict, cvt_available_relations, processed_cvt_nodes, abandoned_relations, cur_call_time, cur_token

def add_pre_info(add_ent_list, depth_ent_rel_ent_dict, new_ent_rel_ent_dict, entid_name, name_entid, args):
    add_entities_id = sorted(add_ent_list)
    add_relations, add_head = [], []
    topic_ent = set()

    for cur_ent in add_entities_id:
        flag = 0
        for depth, ent_rel_ent_dict in depth_ent_rel_ent_dict.items():
            for topic_e, h_t_dict in ent_rel_ent_dict.items():
                for h_t, r_e_dict in h_t_dict.items():
                    for rela, e_list in r_e_dict.items():
                        if cur_ent in e_list:
                            if topic_e not in new_ent_rel_ent_dict.keys():
                                new_ent_rel_ent_dict[topic_e] = {}
                            if h_t not in new_ent_rel_ent_dict[topic_e].keys():
                                new_ent_rel_ent_dict[topic_e][h_t] = {}
                            if rela not in new_ent_rel_ent_dict[topic_e][h_t].keys():
                                new_ent_rel_ent_dict[topic_e][h_t][rela] = []
                            if cur_ent not in new_ent_rel_ent_dict[topic_e][h_t][rela]:
                                new_ent_rel_ent_dict[topic_e][h_t][rela].append(cur_ent)
                            
                            if not flag:
                                add_relations.append(rela)
                                if h_t == 'head':
                                    add_head.append(True)
                                else:
                                    add_head.append(False)
                                flag = 1


        if not flag:
            print('none pre relation')
            print(cur_ent)
            flag = 1
            add_head.append(-1)
            add_relations.append('')
            if cur_ent not in new_ent_rel_ent_dict.keys():
                new_ent_rel_ent_dict[cur_ent] = {}

    return add_entities_id, add_relations, add_head, new_ent_rel_ent_dict

def update_memory(question, subquestions, ent_rel_ent_dict, entid_name, cluster_chain_of_entities, q_mem_f_path, args):
    with open(q_mem_f_path+'/mem', 'r', encoding='utf-8') as f:
        his_mem = f.read()
    prompt = update_mem_prompt + question + '\nSubobjectives: '+str(subquestions)+'\nMemory: ' + his_mem

    chain_prompt = ''
    for topic_e, h_t_dict in sorted(ent_rel_ent_dict.items()):
        for h_t, r_e_dict in sorted(h_t_dict.items()):
            for rela, e_list in sorted(r_e_dict.items()):
                sorted_e_list = [entid_name[e_id] for e_id in sorted(e_list)]
                chain_prompt += entid_name[topic_e] + ' ' + rela + ' ' + str(sorted_e_list) + '\n'

    prompt += "\nKnowledge Triplets:\n" + chain_prompt

    response, token_num = run_llm(prompt, args.temperature_reasoning, args.max_length, args.opeani_api_keys, args.LLM_type, False, False)
    
    mem = extract_memory(response)
    print(mem)
    with open(q_mem_f_path+'/mem', 'w', encoding='utf-8') as f:
        f.write(mem)
    return token_num


def reasoning(question, subquestions, ent_rel_ent_dict, entid_name, cluster_chain_of_entities, q_mem_f_path, args):
    with open(q_mem_f_path+'/mem', 'r', encoding='utf-8') as f:
        his_mem = f.read()

    prompt = answer_depth_prompt + question + '\nMemory: ' + his_mem

    chain_prompt = ''

    for topic_e, h_t_dict in sorted(ent_rel_ent_dict.items()):
        for h_t, r_e_dict in sorted(h_t_dict.items()):
            for rela, e_list in sorted(r_e_dict.items()):
                sorted_e_list = [entid_name[e_id] for e_id in sorted(e_list)]
                chain_prompt += entid_name[topic_e] + ', ' + rela + ', ' + str(sorted_e_list) + '\n'

    prompt += "\nKnowledge Triplets:\n" + chain_prompt

    response, token_num = run_llm(prompt, args.temperature_reasoning, args.max_length, args.opeani_api_keys, args.LLM_type, False)
    
    answer, reason, sufficient = extract_reason_and_anwer(response)
    return response, answer, sufficient, token_num

    



