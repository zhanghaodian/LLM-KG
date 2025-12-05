from tqdm import tqdm
import argparse
from utils import *
from freebase_func import *
import os
import json
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
os.environ['DEEPSEEK_API_KEY'] = "sk-073ba13060a74996b90a7f8d163300a3"
def repeat_unanswer(dataset, datas, question_string, model_name):
    answered_set = set()
    new_data = []

    # 检查两个文件路径
    file_paths = [
        # '/root/autodl-tmp/pog/PoG-main/our_result/cwq_deepseek-chat_1202.jsonl',
        # '/root/autodl-tmp/pog/PoG-main/PoG/1111True.jsonl',
        # '/root/autodl-tmp/pog/PoG-main/PoG/PoG_grailqa_deepseek-chat_1202.jsonl',
        '/root/autodl-tmp/pog/PoG-main/PoG/PoG_cwq_1202_error_deepseek-chat_1205.jsonl'
    ]
    
    for file_path in file_paths:
        if os.path.exists(file_path):
            with open(file_path, 'r', encoding='utf-8') as file:
                for line in file:
                    data = json.loads(line) 
                    answered_set.add(data[question_string])

    for x in datas:
        if x[question_string] not in answered_set:
            new_data.append(x)
    print(len(new_data))

    return new_data

def get_one_data(datas, question_string, question):
    for data in datas:
        if data[question_string] == question:
            return [data]

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=str,
                        default="error1_webqsp_1202", help="choose the dataset.")
    parser.add_argument("--max_length", type=int,
                        default=4096, help="the max length of LLMs output.")
    parser.add_argument("--temperature_exploration", type=float,
                        default=0.3, help="the temperature in exploration stage.")
    parser.add_argument("--temperature_reasoning", type=float,
                        default=0.3, help="the temperature in reasoning stage.")
    parser.add_argument("--depth", type=int,
                        default=4, help="choose the search depth of PoG.")
    parser.add_argument("--remove_unnecessary_rel", type=bool,
                        default=True, help="whether removing unnecessary relations.")
    parser.add_argument("--LLM_type", type=str,
                        default="deepseek-chat", help="base LLM model.")
    parser.add_argument("--opeani_api_keys", type=str,
                        default="", help="if the LLM_type is gpt-3.5-turbo or gpt-4, you need add your own openai api keys.")

    args = parser.parse_args()
    datas, question_string = prepare_dataset(args.dataset)
    
    # eligible_datas = [item for item in datas if isinstance(item.get(question_string), str)]
    # if not eligible_datas:
    #     print("❌ 数据集中不存在可用问题，程序退出")
    #     exit(1)

    # sample_size = args.sample_size
    # sample_cache_path = args.sample_cache
    # if not os.path.isabs(sample_cache_path):
    #     sample_cache_path = os.path.abspath(os.path.join(os.path.dirname(__file__), sample_cache_path))

    # if sample_size > 0:
    #     if os.path.exists(sample_cache_path):
    #         with open(sample_cache_path, 'r', encoding='utf-8') as cache_file:
    #             cached_questions = json.load(cache_file)
    #         cached_set = set(cached_questions)
    #         datas = [item for item in eligible_datas if item.get(question_string) in cached_set]
    #         missing = len(cached_set) - len(datas)
    #         print(f"✅ 从缓存中加载 {len(cached_set)} 个问题: {sample_cache_path}")
    #         if missing > 0:
    #             print(f"⚠️ 有 {missing} 个缓存问题在当前数据集中缺失")
    #     else:
    #         rng = random.Random(args.sample_seed)
    #         if sample_size >= len(eligible_datas):
    #             sampled_datas = eligible_datas
    #         else:
    #             sampled_datas = rng.sample(eligible_datas, sample_size)
    #         cached_questions = [item.get(question_string) for item in sampled_datas]
    #         os.makedirs(os.path.dirname(sample_cache_path), exist_ok=True)
    #         with open(sample_cache_path, 'w', encoding='utf-8') as cache_file:
    #             json.dump(cached_questions, cache_file, ensure_ascii=False, indent=2)
    #         datas = sampled_datas
    #         print(f"✅ 随机抽取 {len(datas)} 个问题并写入 {sample_cache_path}")
    # else:
    #     datas = eligible_datas
    #     print("ℹ️ sample_size <= 0，使用全部可用问题")

    # if not datas:
    #     print("❌ 经过抽样后没有可处理的问题，程序退出")
    #     exit(1)

    # print(f"本次运行将处理 {len(datas)} 个问题")
    # TARGET_QUESTION = "What country that Japan exports to has an ISO of 3166-1 alpha-3?"
    # datas = get_one_data(datas, question_string, TARGET_QUESTION)
    # if len(datas) == 0:
    #     print(f"❌ Question not found: {TARGET_QUESTION}")
    #     exit(1)
    # datas = repeat_unanswer(args.dataset, datas, question_string, args.LLM_type)
    # if findone:
    #     datas = get_one_data(datas, question_string, 'Which countries both contain the Delnita River and fall in Eastern Europe?')
    #     print(datas)
    model = SentenceTransformer('/root/autodl-tmp/pog/PoG-main/model/msmarco-distilbert-base-tas-bl/msmarco-distilbert-base-tas-b')
    part_q = False
    if part_q:
        q_set = []
        f = open('../eval/analysis_question', 'r', encoding='utf-8')
        for line in f.readlines():
            q_set.append(line.strip())

    print("Start Running PoG on %s dataset." % args.dataset)
    MAX_WORKERS = max(1, min(10, len(datas)))

    def process_single_question(data):
        if part_q and data[question_string] not in q_set:
            return "skipped"
        try:
            start_time = time.time()
            call_num = 0
            all_t = {'total': 0, 'input': 0, 'output': 0}

            question = data[question_string]
            print('New question start:', question)
            q_mem_f_path = '../mem/'+args.dataset+'/'+args.LLM_type+'/'+question[:255]
            os.makedirs(q_mem_f_path, exist_ok=True)
            with open(q_mem_f_path+'/mem', 'w', encoding='utf-8') as f:
                pass

            topic_entity = data['topic_entity']
            
            call_num += 1
            sub_questions, token_num = get_subquestions(q_mem_f_path, question, topic_entity, args)

            print('Sub-questions:', sub_questions)
            for kk in token_num.keys():
                all_t[kk] += token_num[kk]
            cluster_chain_of_entities = []
            depth_ent_rel_ent_dict = {}
            reverse_rec = {'time': 0, 'ent': []}
            cvt_available_relations = {}  # {cvt_id: {'head': [...], 'tail': [...], 'source_entity': src_id}}
            processed_cvt_nodes = set()
            abandoned_relations = set()

            entid_name = {}
            name_entid = {}
            for e_id, e_name in topic_entity.items():
                entid_name[e_id] = e_name
                name_entid[e_name] = e_id

            if len(topic_entity) == 0:
                call_num += 1
                results, token_num = generate_without_explored_paths(question, sub_questions, args)
                for kk in token_num.keys():
                    all_t[kk] += token_num[kk]
                
                new_e_rev_list = [entid_name[x] for x in reverse_rec['ent']]
                reverse_rec['ent'] = new_e_rev_list
                save_2_jsonl(question, question_string, results, [], call_num, all_t, start_time, file_name=args.dataset+'_'+args.LLM_type+'_'+'1205')
                return "no_topic_entity"

            pre_relations = []
            pre_heads= [-1] * len(topic_entity)
            flag_printed = False
            for depth in range(1, args.depth+1):
                print(f"\n{'='*80}")
                print(f"开始探索 Depth {depth}")
                print(f"当前要探索的实体数量: {len(topic_entity)}")
                print(f"实体列表: {list(topic_entity.values())}")
                print(f"{'='*80}\n")
                
                current_entity_relations_list = []
                i=0
                for entity in topic_entity:
                    if entity!="[FINISH_ID]":
                        call_num += 1
                        entity_pre_relation = pre_relations[i] if i < len(pre_relations) else ''
                        
                        print(f"\n>>> 开始处理实体 [{i+1}/{len(topic_entity)}]: {topic_entity[entity]} ({entity})")
                        print(f"    上一跳关系: {entity_pre_relation}, 方向: {pre_heads[i]}")
                        
                        retrieve_relations, token_num = relation_search_prune(entity, sub_questions, topic_entity[entity], entity_pre_relation, pre_heads[i], question, args, cvt_available_relations)
                        print(f"<<< 剪支后的retrieve_relations ({len(retrieve_relations)} 个): {retrieve_relations}")

                        for kk in token_num.keys():
                            all_t[kk] += token_num[kk]
                        current_entity_relations_list.extend(retrieve_relations)
                    i+=1
                total_candidates = []
                total_relations = []
                total_entities_id = [] 
                total_topic_entities = [] 
                total_head = []

                print(f"\n{'~'*80}")
                print(f"开始构建 ent_rel_ent_dict，当前关系数量: {len(current_entity_relations_list)}")
                print(f"{'~'*80}")
                
                ent_rel_ent_dict = {}
                for idx, ent_rel in enumerate(current_entity_relations_list):
                    # print(f"\n[{idx+1}/{len(current_entity_relations_list)}] 处理关系: {ent_rel}")
                    
                    if ent_rel['entity'] not in ent_rel_ent_dict.keys():
                        ent_rel_ent_dict[ent_rel['entity']] = {}

                    if ent_rel['head']:
                        head_or_tail = 'head'
                        # print(f"  → 执行 entity_search (正向): {ent_rel['relation']}")
                        entity_candidates_id = entity_search(ent_rel['entity'], ent_rel['relation'], True)
                    else:
                        head_or_tail = 'tail'
                        # print(f"  → 执行 entity_search (反向): {ent_rel['relation']}")
                        entity_candidates_id = entity_search(ent_rel['entity'], ent_rel['relation'], False)

                    # print(f"  ← entity_search 返回 {len(entity_candidates_id)} 个候选实体")
                    
                    if len(entity_candidates_id) == 0:
                        print('  ⚠️  该关系未找到尾实体:', ent_rel)
                        continue

                    # 添加实体数量限制，避免关系爆炸
                    MAX_ENTITIES_PER_RELATION = 2000
                    if len(entity_candidates_id) > MAX_ENTITIES_PER_RELATION:
                        print(f'  ⚠️  跳过该关系：候选实体过多 ({len(entity_candidates_id)} > {MAX_ENTITIES_PER_RELATION}): {ent_rel}')
                        continue

                    entity_candidates, entity_candidates_id, _ = provide_triple(entity_candidates_id, ent_rel['relation'])

                    name_entid.update(dict(zip(entity_candidates, entity_candidates_id)))
                    entid_name.update(dict(zip(entity_candidates_id, entity_candidates)))

                    # 过滤自环和CVT回指源实体的路径
                    # 如果当前实体是CVT节点，还需要过滤掉指向其源实体的候选
                    cvt_source_entity = None
                    if ent_rel['entity'] in cvt_available_relations:
                        cvt_source_entity = cvt_available_relations[ent_rel['entity']].get('source_entity')
                    
                    non_self_entity_ids = []
                    for ent_id in entity_candidates_id:
                        # 过滤自环
                        if ent_id == ent_rel['entity']:
                            continue
                        # 过滤CVT回指源实体（防止 entity->rel->cvt->rel->entity）
                        if cvt_source_entity and ent_id == cvt_source_entity:
                            continue
                        non_self_entity_ids.append(ent_id)

                    if non_self_entity_ids:
                        non_self_candidates = [entid_name[ent_id] for ent_id in non_self_entity_ids]
                    else:
                        non_self_candidates = []

                    if non_self_entity_ids:
                        if head_or_tail not in ent_rel_ent_dict[ent_rel['entity']].keys():
                            ent_rel_ent_dict[ent_rel['entity']][head_or_tail] = {}

                        if ent_rel['relation'] not in ent_rel_ent_dict[ent_rel['entity']][head_or_tail].keys():
                            ent_rel_ent_dict[ent_rel['entity']][head_or_tail][ent_rel['relation']] = []

                        for retrive_ent in non_self_entity_ids:
                            if retrive_ent not in ent_rel_ent_dict[ent_rel['entity']][head_or_tail][ent_rel['relation']]:
                                ent_rel_ent_dict[ent_rel['entity']][head_or_tail][ent_rel['relation']].append(retrive_ent)

                        total_candidates, total_relations, total_entities_id, total_topic_entities, total_head = update_history(non_self_candidates, ent_rel, non_self_entity_ids, total_candidates, total_relations, total_entities_id, total_topic_entities, total_head)

                depth_ent_rel_ent_dict[depth] = ent_rel_ent_dict


                # print('\n--------剪支前的实体-关系-实体字典--------')
                # print(convert_dict_name(ent_rel_ent_dict, entid_name))

                if len(total_candidates) == 0:
                    print("\n⚠️  total_candidates 为空，提前停止")
                    new_e_rev_list = [entid_name[x] for x in reverse_rec['ent']]
                    reverse_rec['ent'] = new_e_rev_list
                    half_stop(question, question_string, sub_questions, cluster_chain_of_entities, depth, call_num, all_t, start_time, args)
                    flag_printed = True
                    break
                
                # print(f"\n{'='*80}")
                # print(f"调用 entity_condition_prune")
                # print(f"  - total_candidates 数量: {len(total_candidates)}")
                # print(f"  - total_entities_id 数量: {len(total_entities_id)}")
                # print(f"  - ent_rel_ent_dict 实体数: {len(ent_rel_ent_dict)}")
                # print(f"{'='*80}")
                
                flag, chain_of_entities, entities_id, pre_relations, pre_heads, new_ent_rel_ent_dict, cvt_relations_dict, processed_cvt_nodes, abandoned_relations, cur_call_time, cur_token = entity_condition_prune(question, total_entities_id, total_relations, total_candidates, total_topic_entities, total_head, ent_rel_ent_dict, entid_name, name_entid, args, model, sub_questions, processed_cvt_nodes, abandoned_relations)
                
                # print(f"\n{'='*80}")
                # print(f"entity_condition_prune 完成")
                # print(f"  - flag: {flag}")
                # print(f"  - 返回的 entities_id 数量: {len(entities_id)}")
                # print(f"{'='*80}")
                cluster_chain_of_entities.append(chain_of_entities)
                
                cvt_available_relations.update(cvt_relations_dict)

                call_num += cur_call_time
                for kk in cur_token.keys():
                    all_t[kk] += cur_token[kk]


                # print('--------剪支后的实体-关系-实体字典--------')
                # print(convert_dict_name(new_ent_rel_ent_dict, entid_name))

                if flag:
                    call_num += 1
                    token_num = update_memory(question, sub_questions, new_ent_rel_ent_dict, entid_name, cluster_chain_of_entities, q_mem_f_path, args)
                    for kk in token_num.keys():
                        all_t[kk] += token_num[kk]

                    call_num += 1
                    results, answer, sufficient, token_num = reasoning(question, sub_questions, new_ent_rel_ent_dict, entid_name, cluster_chain_of_entities, q_mem_f_path, args)
                    for kk in token_num.keys():
                        all_t[kk] += token_num[kk]


                    if str(answer).lower() == 'null' or str(answer).lower() == 'none'  or str(answer).startswith('m.') or str(answer).startswith('["m.') or str(answer).startswith("['m.") or 'yes' not in str(sufficient).lower():
                        stop = False
                    else:
                        stop = True

                    if stop:
                        print("PoG stoped at depth %d." % depth)
                        new_e_rev_list = [entid_name[x] for x in reverse_rec['ent']]
                        reverse_rec['ent'] = new_e_rev_list
                        save_2_jsonl(question, question_string, results, cluster_chain_of_entities, call_num, all_t, start_time, file_name=args.dataset+'_'+args.LLM_type+'_'+'1205')
                        flag_printed = True
                        break
                    else:
                        print("depth %d still not find the answer." % depth)
                        # 纠错功能已禁用(消融实验)
                        # add_ent_list = []
                        # if reverse_rec['time']<5:
                        #     entities_id, add_ent_list, cur_call_time, cur_token = if_finish_list(question, entities_id, depth_ent_rel_ent_dict, entid_name, name_entid, q_mem_f_path, results, cluster_chain_of_entities, args, model, processed_cvt_nodes)
                        #     call_num += cur_call_time
                        #     for kk in cur_token.keys():
                        #         all_t[kk] += cur_token[kk]
                        #     add_ent_list = [ent for ent in add_ent_list if ent not in reverse_rec['ent']]
                        #
                        # if add_ent_list:
                        #     reverse_rec['time'] += 1
                        #     reverse_rec['ent'] += add_ent_list
                        #
                        #     add_ent_list, add_pre_relations, add_pre_heads, new_ent_rel_ent_dict = add_pre_info(add_ent_list, depth_ent_rel_ent_dict, new_ent_rel_ent_dict, entid_name, name_entid, args) 
                        #     pre_relations += add_pre_relations
                        #     pre_heads += add_pre_heads
                        #     entities_id += add_ent_list

                        if not entities_id or depth >= args.depth:
                            print(f"\n🛑 停止条件触发")
                            new_e_rev_list = [entid_name[x] for x in reverse_rec['ent']]
                            reverse_rec['ent'] = new_e_rev_list
                            half_stop(question, question_string, sub_questions, cluster_chain_of_entities, depth, call_num, all_t, start_time, args)
                            flag_printed = True
                            break
                        else:
                            print(f"\n继续探索: entities_id数量={len(entities_id)}")
                            topic_entity = {}
                            for entity in entities_id:
                                if if_topic_non_retrieve(entity):
                                    continue
                                if entity.startswith("m.") or entity.startswith("g."):
                                    topic_entity[entity] = entid_name[entity]
                            # print(f"构建topic_entity完成: {len(topic_entity)} 个实体")

                else:
                    new_e_rev_list = [entid_name[x] for x in reverse_rec['ent']]
                    reverse_rec['ent'] = new_e_rev_list
                    half_stop(question, question_string, sub_questions, cluster_chain_of_entities, depth, call_num, all_t, start_time, args)
                    flag_printed = True
                    break
            
            if not flag_printed:
                print("\n⚠️  完成所有深度探索但未找到答案,使用LLM直接回答")
                call_num += 1
                results, token_num = generate_without_explored_paths(question, sub_questions, args)
                for kk in token_num.keys():
                    all_t[kk] += token_num[kk]
                
                new_e_rev_list = [entid_name[x] for x in reverse_rec['ent']]
                reverse_rec['ent'] = new_e_rev_list
                save_2_jsonl(question, question_string, results, [], call_num, all_t, start_time, file_name=args.dataset+'_'+args.LLM_type+'_'+'1205')
            return "done"
        except Exception as e:
            print(f"\n❌ 处理问题时出现异常: {type(e).__name__}: {str(e)}")
            import traceback
            traceback.print_exc()
            return "error"

    filtered_datas = datas if not part_q else [d for d in datas if d[question_string] in q_set]

    if not filtered_datas:
        print("No questions to process after filtering part_q conditions.")
    else:
        with tqdm(total=len(filtered_datas), desc="Processing questions", smoothing=0) as pbar:
            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                futures = [executor.submit(process_single_question, data) for data in filtered_datas]
                for future in as_completed(futures):
                    try:
                        future.result()
                    except Exception as e:
                        print(f"\n❌ 未捕获的线程异常: {type(e).__name__}: {str(e)}")
                        import traceback
                        traceback.print_exc()
                    finally:
                        pbar.update(1)
