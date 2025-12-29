from prompt_list import *
import json
import time
import openai
import re
import requests
import random
from prompt_list import *
from sentence_transformers import util
from sentence_transformers import SentenceTransformer
import os
import threading
from openai import OpenAI
os.environ["OPENAI_BASE_URL"] = "https://api.openai-hk.com"
color_yellow = "\033[93m"
color_green = "\033[92m"
color_red= "\033[91m"
color_end = "\033[0m"

file_write_lock = threading.Lock()

def retrieve_top_docs(query, docs, model, width=3):
    query_emb = model.encode(query)
    doc_emb = model.encode(docs)
    scores = util.dot_score(query_emb, doc_emb)[0].cpu().tolist()
    doc_score_pairs = sorted(list(zip(docs, scores)), key=lambda x: x[1], reverse=True)
    top_docs = [pair[0] for pair in doc_score_pairs[:width]]
    top_scores = [pair[1] for pair in doc_score_pairs[:width]]
    return top_docs, top_scores

# def run_llm(prompt, temperature, max_tokens, opeani_api_keys,
#             engine="gpt-3.5-turbo", print_in=True, print_out=True):

#     # if print_in:
#     #     print(color_green + prompt + color_end)

#     if 'gpt' in engine:
#         messages = [
#             {"role": "system", "content": "You are an AI assistant that helps people find information."},
#             {"role": "user", "content": prompt}
#         ]

#         # ====== 仅修改后的部分（替代 openai SDK） ======
#         url = "https://api.openai-hk.com/v1/chat/completions"

#         headers = {
#             "Content-Type": "application/json",
#             "Authorization": f"Bearer {opeani_api_keys}"
#         }

#         data = {
#             "model": engine,
#             "messages": messages,
#             "temperature": temperature,
#             "max_tokens": max_tokens,
#             "frequency_penalty": 0,
#             "presence_penalty": 0
#         }

#         response = requests.post(
#             url,
#             headers=headers,
#             data=json.dumps(data).encode("utf-8")
#         )

#         completion = response.json()
#         # ====== 修改部分结束 ======

#         result = completion["choices"][0]["message"]["content"]

#         # usage 兼容
#         if "usage" in completion:
#             token_num = {
#                 "total": completion["usage"].get("total_tokens", 0),
#                 "input": completion["usage"].get("prompt_tokens", 0),
#                 "output": completion["usage"].get("completion_tokens", 0)
#             }
#         else:
#             token_num = {"total": 0, "input": 0, "output": 0}

#         if print_out:
#             print(color_yellow + result + color_end)

#         return result, token_num

def run_llm(prompt, temperature, max_tokens, opeani_api_keys, engine="deepseek-chat", 
            stop=["\n\n"], is_final_answer=False, max_new_tokens=1024, do_print=True):
    """
    调用 DeepSeek API
    """
    # if do_print:
    #     # 绿色打印输入
    #     print('\033[92m' + '######## Prompt Start ########')
    #     print(prompt)
    #     print('-------- Prompt End --------' + '\033[0m')
    
    # 初始化 DeepSeek 客户端
    client = OpenAI(
        api_key=os.environ.get('DEEPSEEK_API_KEY'),  # 从环境变量读取
        base_url="https://api.deepseek.com"
    )
    
    # 构建消息
    messages = [
        {"role": "system", "content": "You are an AI assistant that helps with knowledge graph reasoning and question answering."},
        {"role": "user", "content": prompt}
    ]
    
    try:
        # 调用 DeepSeek API
        completion = client.chat.completions.create(
            model=engine,  # "deepseek-chat"
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=False
        )
        
        # 提取结果
        result = completion.choices[0].message.content
        
        # Token 统计
        token_num = {
            "total": completion.usage.total_tokens,
            "input": completion.usage.prompt_tokens,
            "output": completion.usage.completion_tokens
        }
        return result, token_num
    
    except Exception as e:
        print(f"Error calling DeepSeek API: {e}")
        return "", {"total": 0, "input": 0, "output": 0}


def convert_dict_name(ent_rel_ent_dict, entid_name):
    name_dict = {}
    for topic_e, h_t_dict in ent_rel_ent_dict.items():
        if entid_name[topic_e] not in name_dict.keys():
            name_dict[entid_name[topic_e]] = {}

        for h_t, r_e_dict in h_t_dict.items():
            if h_t not in name_dict[entid_name[topic_e]].keys():
                name_dict[entid_name[topic_e]][h_t] = {}
            
            for rela, e_list in r_e_dict.items():
                if rela not in name_dict[entid_name[topic_e]][h_t].keys():
                    name_dict[entid_name[topic_e]][h_t][rela] = []
                for ent in e_list:
                    if entid_name[ent] not in name_dict[entid_name[topic_e]][h_t][rela]:
                        name_dict[entid_name[topic_e]][h_t][rela].append(entid_name[ent])
    return name_dict

    

def save_2_jsonl(question, question_string, answer, cluster_chain_of_entities, call_num, all_t, start_time, file_name):
    tt = time.time()-start_time
    dict = {question_string:question, "results": answer, "reasoning_chains": cluster_chain_of_entities, "call_num": call_num, "total_token": all_t['total'], "input_token": all_t['input'], "output_token": all_t['output'], "time": tt}
    with file_write_lock:
        with open("PoG_{}.jsonl".format(file_name), "a") as outfile:
            json_str = json.dumps(dict)
            outfile.write(json_str + "\n")

def extract_add_ent(string):
    first_brace_p = string.find('[')
    last_brace_p = string.rfind(']')
    string = string[first_brace_p:last_brace_p+1]
    try:
        new_string = eval(string)
    except:
        s_list = string.split('\', \'')
        if len(s_list) == 1:
            new_string = [s_list[0].strip('[\'').strip('\']')]
        else:
            new_string = [s.strip('[\'').strip('\']') for s in s_list]
    return new_string

def extract_memory(string):
    first_brace_p = string.find('{')
    last_brace_p = string.rfind('}')
    string = string[first_brace_p:last_brace_p+1]
    return string

def extract_reason_and_anwer(string):
    """Parse LLM response for reasoning.

    之所以会出现 AttributeError: 'NoneType' object has no attribute 'group'，
    是因为 re.search 没有匹配到预期字段时会返回 None，随后直接 .group(1) 就会报错。

    DeepSeek/LLM 的输出经常会：
    - 不严格按提示输出 JSON
    - 用单引号/不加引号
    - 字段名变化（Reason vs R, Sufficient 值为 bool 而非字符串）
    - 在 JSON 外包裹解释文字、代码块 ```json

    因此这里做容错解析，并在解析失败时给出可调试的原始片段。
    """
    if string is None:
        return None, None, None

    raw = string

    # 1) 尽量截取最外层 JSON 对象（如果不存在 { }，则保留原字符串）
    first_brace_p = raw.find('{')
    last_brace_p = raw.rfind('}')
    if first_brace_p != -1 and last_brace_p != -1 and last_brace_p > first_brace_p:
        string = raw[first_brace_p:last_brace_p + 1]
    else:
        string = raw

    # 2) 优先尝试 JSON 解析（允许字符串前后有杂质时，上面已截取）
    answer = None
    reason = None
    sufficient = None
    try:
        obj = json.loads(string)
        # 兼容大小写/不同 key
        answer = obj.get('Answer', obj.get('answer'))
        # 原代码用 "R"，有些模型可能返回 "Reason"
        reason = obj.get('R', obj.get('Reason', obj.get('reason')))
        sufficient = obj.get('Sufficient', obj.get('sufficient'))
    except Exception:
        pass

    # 3) 正则兜底：每一步都要判空，避免 .group()
    if answer is None:
        m = re.search(r'"Answer"\s*:\s*"(.*?)"', string, flags=re.DOTALL)
        if m:
            answer = m.group(1)
        else:
            m = re.search(r'"Answer"\s*:\s*(\[[^\]]*\])', string, flags=re.DOTALL)
            if m:
                answer = m.group(1)

    if reason is None:
        m = re.search(r'"R"\s*:\s*"(.*?)"', string, flags=re.DOTALL)
        if m:
            reason = m.group(1)
        else:
            m = re.search(r'"Reason"\s*:\s*"(.*?)"', string, flags=re.DOTALL)
            if m:
                reason = m.group(1)

    if sufficient is None:
        # 兼容 "true/false"、true/false、"yes/no"
        m = re.search(r'"Sufficient"\s*:\s*"(.*?)"', string, flags=re.DOTALL)
        if m:
            sufficient = m.group(1)
        else:
            m = re.search(r'"Sufficient"\s*:\s*(true|false)', string, flags=re.IGNORECASE)
            if m:
                sufficient = m.group(1)

    # 4) 解析失败时输出调试信息（截断避免刷屏），并返回兜底值
    if answer is None or reason is None or sufficient is None:
        preview = raw.replace('\n', ' ')[:500]
        print(f"[WARN] extract_reason_and_anwer parse failed. answer={answer}, reason={reason}, sufficient={sufficient}. raw_preview={preview}")

    print("Answer:", answer)
    print("Reason:", reason)
    print("Sufficient:", sufficient)
    return answer, reason, sufficient

def extract_add_and_reason(string):
    first_brace_p = string.find('{')
    last_brace_p = string.rfind('}')
    string = string[first_brace_p:last_brace_p+1]
    flag = re.search(r'"Add":\s*"(.*?)"', string).group(1)
    reason = re.search(r'"Reason":\s*"(.*?)"', string).group(1)

    print("Add:", flag)
    print("Reason:", reason)
    if 'yes' in flag.lower():
        return True, reason
    else:
        return False, reason
    


def generate_without_explored_paths(question, subquestions, args):
    prompt = cot_prompt + question 

    response, token_num = run_llm(prompt, args.temperature_reasoning, args.max_length, args.opeani_api_keys, args.LLM_type, False)
    return response, token_num

def break_question(question, topic_entities, args): 
    # 构建topic entities字符串
    if topic_entities:
        topic_entities_str = str(list(topic_entities.values()))
    else:
        topic_entities_str = "[]"
    
    prompt = subobjective_prompt + question + "\nTopic Entities: " + topic_entities_str
    response, token_num = run_llm(prompt, args.temperature_reasoning, args.max_length, args.opeani_api_keys, args.LLM_type, False, False)
    first_brace_p = response.find('[')
    last_brace_p = response.rfind(']')
    response = response[first_brace_p:last_brace_p+1]
    return response, token_num

def get_subquestions(q_mem_f_path, question, topic_entities, args):
    sub_questions, token_num = break_question(question, topic_entities, args)
    with open(q_mem_f_path+'/'+'subq', 'w', encoding='utf-8') as f:
        f.write(str(sub_questions))

    return sub_questions, token_num

def if_finish_list(question, lst, depth_ent_rel_ent_dict, entid_name, name_entid, q_mem_f_path, results, cluster_chain_of_entities, args, model, processed_cvt_nodes=None):
    cur_call_time = 0
    cur_token = {'total': 0, 'input': 0, 'output': 0}

    with open(q_mem_f_path+'/mem', 'r', encoding='utf-8') as f:
        his_mem = f.read()

    if all(elem == "[FINISH_ID]" for elem in lst):
        new_lst = []
    else:
        new_lst = [elem for elem in lst if elem != "[FINISH_ID]"]
    
    # 初始化已处理CVT节点集合
    if processed_cvt_nodes is None:
        processed_cvt_nodes = set()
    
    all_ent_set = set()
    for dep, ent_rel_ent_dict in depth_ent_rel_ent_dict.items():
        for topic_e, h_t_dict in ent_rel_ent_dict.items():
            all_ent_set.add(topic_e)
            for h_t, r_e_dict in h_t_dict.items():
                for rela, e_list in r_e_dict.items():
                    if all(entid_name[item].startswith('m.') for item in e_list) and len(e_list)>10:
                        e_list = random.sample(e_list, 10)
                        
                    if len(e_list) > 70:
                        print('··········exceed 70 entities··········')
                        sorted_e_list = [entid_name[e_id] for e_id in e_list]
                        topn_entities, topn_scores = retrieve_top_docs(question, sorted_e_list, model, 70)
                        # print('sentence:', topn_entities)
                        e_list = [name_entid[e_n] for e_n in topn_entities]
                        all_ent_set |= (set(e_list))

    chain_prompt = '\n'.join([', '.join([str(x) for x in chain]) for sublist in cluster_chain_of_entities for chain in sublist])
    
    prompt = judge_reverse+question+'\nEntities set to be retrieved: ' + str(list(set(sorted([entid_name[ent_i] for ent_i in new_lst])))) +'\nMemory: '+his_mem+'\nKnowledge Triplets:'+chain_prompt

    cur_call_time += 1
    response, token_num = run_llm(prompt, args.temperature_reasoning, args.max_length, args.opeani_api_keys, args.LLM_type)
    for kk in token_num.keys():
        cur_token[kk] += token_num[kk]

    flag, reason = extract_add_and_reason(response)

    if flag:
        # 过滤掉已经在new_lst中的实体和已处理的CVT节点
        other_entities = sorted(list(all_ent_set - set(new_lst) - processed_cvt_nodes))
        other_entities_name = [entid_name[ent_i] for ent_i in other_entities]
        
        # 统计过滤的CVT节点数量
        filtered_cvt_count = len(processed_cvt_nodes & all_ent_set)
        if filtered_cvt_count > 0:
            print(f'🚫 过滤掉 {filtered_cvt_count} 个已处理的CVT节点,避免反向探索重复')
        
        print('filter already', [entid_name[ent_i] for ent_i in new_lst], [entid_name[ent_i] for ent_i in all_ent_set], other_entities_name)

        prompt = add_ent_prompt+question+'\nReason: '+reason+'\nCandidate Entities: ' + str(sorted(other_entities_name))+'\nMemory: '+his_mem

        cur_call_time += 1
        response, token_num = run_llm(prompt, args.temperature_reasoning, args.max_length, args.opeani_api_keys, args.LLM_type)

        for kk in token_num.keys():
            cur_token[kk] += token_num[kk]

        add_ent_list = extract_add_ent(response)
        add_ent_list = [name_entid[ent_i] for ent_i in add_ent_list if ent_i in other_entities_name]
        add_ent_list = sorted(add_ent_list)
        if add_ent_list:
            print('add reverse ent:', len(add_ent_list), [entid_name[ent_i] for ent_i in add_ent_list])
            return new_lst, add_ent_list, cur_call_time, cur_token
    return new_lst, [], cur_call_time, cur_token

    
def prepare_dataset(dataset_name):
    if dataset_name == 'error_cwq':
        with open('/root/autodl-tmp/pog/PoG-main/data/error_cwq.json',encoding='utf-8') as f:
            datas = json.load(f)
        question_string = 'question'
    elif dataset_name == 'cwq_depth':
        with open('/root/autodl-tmp/pog/PoG-main/data/cwq_depth.json',encoding='utf-8') as f:
            datas = json.load(f)
        question_string = 'question'
    elif dataset_name == 'cwq':
        with open('/root/autodl-tmp/pog/PoG-main/data/cwq.json',encoding='utf-8') as f:
            datas = json.load(f)
        question_string = 'question'
    elif dataset_name == 'webqsp':
        with open('../../../data/WebQSP.json',encoding='utf-8') as f:
            datas = json.load(f)
        question_string = 'RawQuestion'
    elif dataset_name == 'grailqa':
        with open('../../../data/grailqa.json',encoding='utf-8') as f:
            datas = json.load(f)
        question_string = 'question'
    elif dataset_name == 'error_cwq_1215':
        with open('../../../data/error_cwq_1215.json',encoding='utf-8') as f:
            datas = json.load(f)
        question_string = 'question'
    elif dataset_name == 'cwq_1202_error':
        with open('../../../data/cwq_1202_error.json',encoding='utf-8') as f:
            datas = json.load(f)
        question_string = 'question'
        
    elif dataset_name == 'error_grailqa':
        with open('../data/error_grailqa.json',encoding='utf-8') as f:
            datas = json.load(f)
        question_string = 'question'
    elif dataset_name == 'error_webqsp':
        with open('/root/autodl-tmp/pog/PoG-main/data/error_webqsp.json',encoding='utf-8') as f:
            datas = json.load(f)
        question_string = 'RawQuestion'
    else:
        print("dataset not found, you should pick from {cwq, webqsp, grailqa}.")
        exit(-1)
    return datas, question_string

