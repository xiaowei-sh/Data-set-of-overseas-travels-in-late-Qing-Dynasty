import pandas as pd
import numpy as np
from collections import Counter
from itertools import combinations
import matplotlib
import matplotlib.pyplot as plt
import math


# ============================================================
# 全局绘图设置
# ============================================================
plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

STATES = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H']
reverse_emotion_map = {
    'A': '好奇与探知',
    'B': '震惊与惊奇',
    'C': '羡慕与向往',
    'D': '忧愤与耻辱',
    'E': '焦虑与忧思',
    'F': '质疑与批判',
    'G': '疏离与拒斥',
    'H': '调适与认同',
}
emotion_map = {v: k for k, v in reverse_emotion_map.items()}


# ============================================================
# 1. 读取数据与构建序列
#    序列单元 = (游记作者, 游记题名)，同一作者的不同游记不合并
# ============================================================
df = pd.read_excel('D:\\temp\\Landmarks.xlsx')
df['情感编码'] = df['情感类别'].map(emotion_map)
df = df.dropna(subset=['情感编码'])

journey_sequences = {}
journey_details = {}

for (author, title), g in df.groupby(['游记作者', '游记题名'], sort=False):
    g = g.sort_values('游览序号')
    sequence = ''.join(g['情感编码'].tolist())
    if len(sequence) > 0:
        key = (author, title)
        journey_sequences[key] = sequence
        journey_details[key] = {
            '作者': author,
            '题名': title,
            '记录数': len(g),
            '序列': sequence,
        }

journeys = list(journey_sequences.keys())
journey_labels = [f"{a}｜{t}" for a, t in journeys]

print(f"有效游记(作者×题名)数: {len(journey_sequences)}")
print(f"序列长度范围: {min(len(v) for v in journey_sequences.values())} - "
      f"{max(len(v) for v in journey_sequences.values())}")


# ============================================================
# 2. 基于转移频率构建替换成本矩阵（不使用情感语义分组）
# ============================================================
def build_transition_cost_matrix(sequences, states=STATES, smoothing=1.0):
    """
    公式:
        N(a->b) : 所有序列中相邻出现 a 后紧跟 b 的频次
        N(a->*) : 状态 a 作为前一状态的出转移总数
        P(b|a)  = (N(a->b) + α) / (N(a->*) + α·K),  α=smoothing, K=len(states)
        cost(a,b) = 2 - P(b|a) - P(a|b)   (a ≠ b)
        cost(a,a) = 0
    """
    K = len(states)
    counts = {(a, b): 0 for a in states for b in states}
    row_totals = {a: 0 for a in states}

    for seq in sequences:
        for x, y in zip(seq[:-1], seq[1:]):
            if x in row_totals and y in counts:
                counts[(x, y)] += 1
                row_totals[x] += 1

    trans_probs = {}
    for a in states:
        denom = row_totals[a] + smoothing * K
        for b in states:
            trans_probs[(a, b)] = (counts[(a, b)] + smoothing) / denom

    costs = {}
    for a in states:
        for b in states:
            if a == b:
                costs[(a, b)] = 0.0
            else:
                costs[(a, b)] = 2.0 - trans_probs[(a, b)] - trans_probs[(b, a)]

    return costs, counts, row_totals, trans_probs


substitution_costs, transition_counts, state_out_totals, transition_probs = \
    build_transition_cost_matrix(journey_sequences.values())


# ============================================================
# 3. 最优匹配模型 (Optimal Matching)
# ============================================================
class OptimalMatching:
    def __init__(self, substitution_costs, indel_cost=1.0, states=STATES):
        self.states = states
        self.indel_cost = indel_cost
        self.substitution_costs = substitution_costs

    def _get_cost(self, s1, s2):
        if s1 == s2:
            return 0.0
        return self.substitution_costs.get(
            (s1, s2),
            self.substitution_costs.get((s2, s1), 2.0)
        )

    def distance(self, seq1, seq2):
        m, n = len(seq1), len(seq2)
        D = np.zeros((m + 1, n + 1))

        for i in range(1, m + 1):
            D[i][0] = D[i - 1][0] + self.indel_cost
        for j in range(1, n + 1):
            D[0][j] = D[0][j - 1] + self.indel_cost

        for i in range(1, m + 1):
            for j in range(1, n + 1):
                cost_sub = D[i - 1][j - 1] + self._get_cost(seq1[i - 1], seq2[j - 1])
                cost_del = D[i - 1][j] + self.indel_cost
                cost_ins = D[i][j - 1] + self.indel_cost
                D[i][j] = min(cost_sub, cost_del, cost_ins)

        raw_distance = D[m][n]
        max_cost = max(m, n) * max(self.indel_cost, 2.0)
        normalized = raw_distance / max_cost if max_cost > 0 else 0

        return {
            'raw_distance': raw_distance,
            'normalized_distance': normalized,
            'matrix': D,
        }

    def get_alignment(self, seq1, seq2):
        result = self.distance(seq1, seq2)
        D = result['matrix']
        m, n = len(seq1), len(seq2)

        align1, align2 = [], []
        i, j = m, n

        while i > 0 or j > 0:
            if i > 0 and j > 0:
                cost_sub = D[i - 1][j - 1] + self._get_cost(seq1[i - 1], seq2[j - 1])
                if abs(D[i][j] - cost_sub) < 1e-6:
                    align1.append(seq1[i - 1])
                    align2.append(seq2[j - 1])
                    i -= 1
                    j -= 1
                    continue
            if i > 0:
                cost_del = D[i - 1][j] + self.indel_cost
                if abs(D[i][j] - cost_del) < 1e-6:
                    align1.append(seq1[i - 1])
                    align2.append('-')
                    i -= 1
                    continue
            if j > 0:
                cost_ins = D[i][j - 1] + self.indel_cost
                if abs(D[i][j] - cost_ins) < 1e-6:
                    align1.append('-')
                    align2.append(seq2[j - 1])
                    j -= 1
                    continue

        align1.reverse()
        align2.reverse()
        return ''.join(align1), ''.join(align2)


om = OptimalMatching(substitution_costs=substitution_costs,
                     indel_cost=1.0, states=STATES)

# ============================================================
# 4. 输出插入/删除成本与替换成本矩阵
# ============================================================
print("=" * 70)
print("序列编辑成本设置")
print("=" * 70)
print(f"插入成本 (insertion cost): {om.indel_cost}")
print(f"删除成本 (deletion cost) : {om.indel_cost}")
print("替换成本矩阵来源: 基于相邻情感转移频率（Laplace 平滑 α=1.0）")
print()
print("转移频率替换成本公式:")
print("  N(a->b) : 所有序列中相邻出现 a 后紧跟 b 的频次")
print("  N(a->*) : 状态 a 作为前一状态的出转移总数")
print("  P(b|a)  = (N(a->b) + α) / (N(a->*) + α·K),  α=1.0, K=8")
print("  cost(a,b) = 2 - P(b|a) - P(a|b)   (a ≠ b)")
print("  cost(a,a) = 0")
print()
print("=" * 70)
print("基于转移频率的替换成本矩阵")
print("=" * 70)
print(f"{'':>4}", end="")
for s in STATES:
    print(f"{s:>7}", end="")
print()
for s1 in STATES:
    print(f"{s1:>3}({reverse_emotion_map[s1][:2]})", end="")
    for s2 in STATES:
        print(f"{om._get_cost(s1, s2):>7.2f}", end="")
    print()
print("\n各状态出转移总数 N(a->*):")
for s in STATES:
    print(f"  {s}({reverse_emotion_map[s][:4]}): {state_out_totals[s]}")


# ============================================================
# 5. 计算所有游记两两之间的 OM 距离
# ============================================================
from scipy.cluster.hierarchy import linkage, dendrogram, fcluster, cophenet
from scipy.spatial.distance import squareform

n_journeys = len(journeys)
print(f"\n计算 {n_journeys} 篇游记两两之间的 OM 距离...")
print(f"共需计算 {n_journeys * (n_journeys - 1) // 2} 对")

om_distance_matrix = np.zeros((n_journeys, n_journeys))
om_raw_distance_matrix = np.zeros((n_journeys, n_journeys))
pair_results = []

count = 0
total_pairs = n_journeys * (n_journeys - 1) // 2

for i, j in combinations(range(n_journeys), 2):
    seq1 = journey_sequences[journeys[i]]
    seq2 = journey_sequences[journeys[j]]
    result = om.distance(seq1, seq2)

    om_distance_matrix[i][j] = result['normalized_distance']
    om_distance_matrix[j][i] = result['normalized_distance']
    om_raw_distance_matrix[i][j] = result['raw_distance']
    om_raw_distance_matrix[j][i] = result['raw_distance']

    pair_results.append({
        '游记1_作者': journeys[i][0],
        '游记1_题名': journeys[i][1],
        '游记2_作者': journeys[j][0],
        '游记2_题名': journeys[j][1],
        '序列1长度': len(seq1),
        '序列2长度': len(seq2),
        '原始距离': result['raw_distance'],
        '标准化距离': result['normalized_distance'],
    })

    count += 1
    if count % 1000 == 0:
        print(f"  已完成 {count}/{total_pairs} ({count / total_pairs * 100:.1f}%)")

np.fill_diagonal(om_distance_matrix, 0)
np.fill_diagonal(om_raw_distance_matrix, 0)

upper_tri = om_distance_matrix[np.triu_indices_from(om_distance_matrix, k=1)]
print("\n✓ 计算完成!")
print(f"标准化距离统计: 最小={np.min(upper_tri):.4f}, 最大={np.max(upper_tri):.4f}, "
      f"平均={np.mean(upper_tri):.4f}, 中位数={np.median(upper_tri):.4f}")


# ============================================================
# 6. 层次聚类与树状图
# ============================================================
condensed_dist = squareform(om_distance_matrix)
linkage_matrix = linkage(condensed_dist, method='ward')

fig, ax = plt.subplots(figsize=(28, 12))
dendrogram(linkage_matrix, labels=journey_labels, leaf_rotation=90,
           leaf_font_size=6, ax=ax, color_threshold=0.42)
ax.set_title('晚清域外游记（作者×题名）情感序列层次聚类树状图\n'
             '(基于最优匹配模型 OM 距离，Ward 法)', fontsize=16, fontweight='bold')
ax.set_xlabel('游记（作者｜题名）', fontsize=13)
ax.set_ylabel('OM 标准化距离', fontsize=13)
ax.axhline(y=0.42, color='red', linestyle='--', alpha=0.7,
           label='着色参考线=0.42（仅用于分支着色，不决定聚类）')
ax.legend(fontsize=11)
plt.tight_layout()
plt.savefig('D:\\temp\\om\\om_dendrogram_full.png', dpi=300, bbox_inches='tight')
plt.show()
print("✓ 树状图已保存")


# ============================================================
# 7. 评估聚类数并自动确定最优聚类数
# ============================================================
coph_corr, _ = cophenet(linkage_matrix, condensed_dist)
print(f"Cophenetic 相关系数: {coph_corr:.4f}")

from sklearn.metrics import silhouette_score

print("\n" + "=" * 70)
print("不同聚类数的轮廓系数评估")
print("=" * 70)

best_n = 2
best_score = -1

# 为了避免聚类数过大导致每簇样本过少，上限设为 min(10, n_journeys-1)
max_k = min(10, n_journeys - 1)
for n_cl in range(2, max_k + 1):
    cl = fcluster(linkage_matrix, n_cl, criterion='maxclust')
    # 轮廓系数需要簇的个数至少为2且每个簇至少有1个样本
    if len(set(cl)) > 1:
        try:
            score = silhouette_score(om_distance_matrix, cl, metric='precomputed')
            marker = " ← 最优" if score > best_score else ""
            if score > best_score:
                best_score = score
                best_n = n_cl
            print(f"  聚类数={n_cl:2d}: 轮廓系数={score:.4f}{marker}")
        except Exception as e:
            print(f"  聚类数={n_cl:2d}: 计算失败 ({e})")
            
print(f"\n自动确定的最优聚类数: {best_n} (轮廓系数={best_score:.4f})")


# ============================================================
# 8. 采用最优聚类数进行汇总
# ============================================================
n_clusters = best_n
clusters = fcluster(linkage_matrix, n_clusters, criterion='maxclust')
print(f"采用自动计算的最优聚类数: n_clusters = {n_clusters}")

# 动态生成簇名称
cluster_names = {}
cluster_short_names = {}

for c in range(1, n_clusters + 1):
    member_indices = [i for i in range(n_journeys) if clusters[i] == c]
    members = [journeys[i] for i in member_indices]
    
    cluster_emotions = []
    for key in members:
        cluster_emotions.extend(list(journey_sequences[key]))
    emotion_counts = Counter(cluster_emotions)
    total = sum(emotion_counts.values())
    
    if total > 0:
        top2 = sorted(emotion_counts.items(), key=lambda x: x[1], reverse=True)[:2]
        top1_name = reverse_emotion_map[top2[0][0]]
        top2_name = reverse_emotion_map[top2[1][0]] if len(top2) > 1 else ""
        
        if top2[0][1] / total > 0.4:
            desc = f"{top1_name}主导型"
        else:
            desc = f"{top1_name}-{top2_name}混合型"
    else:
        desc = "未知型"
        
    cluster_names[c] = f"簇{c}: {desc}"
    cluster_short_names[c] = f"簇{c}: {desc}"

cluster_summary = {}
for c in range(1, n_clusters + 1):
    member_indices = [i for i in range(n_journeys) if clusters[i] == c]
    members = [journeys[i] for i in member_indices]

    cluster_emotions = []
    for key in members:
        cluster_emotions.extend(list(journey_sequences[key]))

    emotion_counts = Counter(cluster_emotions)
    total = sum(emotion_counts.values())

    if len(members) > 1:
        intra = [om_distance_matrix[i][j]
                 for i in member_indices for j in member_indices if i < j]
        avg_intra = float(np.mean(intra))
    else:
        avg_intra = 0.0

    cluster_summary[c] = {
        'members': members,
        'member_indices': member_indices,
        'emotion_counts': emotion_counts,
        'total': total,
        'avg_intra_distance': avg_intra,
    }

    print(f"\n{'─' * 80}")
    print(f"【簇 {c}】{len(members)} 篇游记 | 簇内平均距离: {avg_intra:.4f}")
    print(f"名称: {cluster_names[c]}")
    print(f"{'─' * 80}")
    for m in members:
        print(f"    {m[0]}｜{m[1]}")
    print("  情感分布:")
    for code in STATES:
        cnt = emotion_counts.get(code, 0)
        pct = cnt / total * 100 if total > 0 else 0
        bar = '█' * int(pct / 2)
        print(f"    {code} {reverse_emotion_map[code][:6]:6s}: "
              f"{pct:5.1f}% ({cnt:4d}次) {bar}")


# ============================================================
# 9. 边际分布对比图（自适应画布大小）
# ============================================================
emotion_labels = ['A\n好奇', 'B\n震惊', 'C\n羡慕', 'D\n忧愤',
                  'E\n焦虑', 'F\n质疑', 'G\n疏离', 'H\n认同']
colors = ['#3498db', '#e74c3c', '#2ecc71', '#9b59b6',
          '#f39c12', '#1abc9c', '#95a5a6', '#e67e22']

n_plots = n_clusters + 1  # 加上最后一张总体分布图
n_cols = 3
n_rows = math.ceil(n_plots / n_cols)

fig, axes = plt.subplots(n_rows, n_cols, figsize=(6 * n_cols, 6 * n_rows))
axes = axes.flatten()

for c in range(1, n_clusters + 1):
    ax = axes[c - 1]
    counts = cluster_summary[c]['emotion_counts']
    total = cluster_summary[c]['total']
    pcts = [counts.get(code, 0) / total * 100 if total > 0 else 0 for code in STATES]
    bars = ax.bar(range(8), pcts, color=colors, edgecolor='black', linewidth=0.5)
    ax.set_xticks(range(8))
    ax.set_xticklabels(emotion_labels, fontsize=9)
    ax.set_ylabel('百分比 (%)', fontsize=10)
    ax.set_title(cluster_short_names[c], fontsize=11, fontweight='bold')
    ax.set_ylim(0, max(55, max(pcts)*1.1) if total > 0 else 55)
    ax.grid(axis='y', alpha=0.3)
    for bar, pct in zip(bars, pcts):
        if pct > 3:
            ax.text(bar.get_x() + bar.get_width() / 2., bar.get_height() + 1,
                    f'{pct:.1f}%', ha='center', va='bottom',
                    fontsize=8, fontweight='bold')

ax = axes[n_clusters]
all_emotions = [ch for seq in journey_sequences.values() for ch in seq]
all_counts = Counter(all_emotions)
all_total = sum(all_counts.values())
all_pcts = [all_counts.get(code, 0) / all_total * 100 if all_total > 0 else 0
            for code in STATES]
bars = ax.bar(range(8), all_pcts, color=colors, edgecolor='black',
              linewidth=0.5, alpha=0.8)
ax.set_xticks(range(8))
ax.set_xticklabels(emotion_labels, fontsize=9)
ax.set_ylabel('百分比 (%)', fontsize=10)
ax.set_title('全部游记总体分布', fontsize=11, fontweight='bold')
ax.set_ylim(0, max(55, max(all_pcts)*1.1) if all_total > 0 else 55)
ax.grid(axis='y', alpha=0.3)
for bar, pct in zip(bars, all_pcts):
    if pct > 3:
        ax.text(bar.get_x() + bar.get_width() / 2., bar.get_height() + 1,
                f'{pct:.1f}%', ha='center', va='bottom',
                fontsize=8, fontweight='bold')

# 关闭多余的子图
for i in range(n_plots, len(axes)):
    axes[i].axis('off')

plt.suptitle('各簇情感状态边际百分比（仅描述构成，不反映顺序结构）',
             fontsize=15, fontweight='bold', y=1.02)
plt.tight_layout()
plt.savefig('D:\\temp\\om\\om_cluster_comparison.png', dpi=300, bbox_inches='tight')
plt.show()
print("✓ 边际分布对比图已保存")


# ============================================================
# 10. 补充证据 (1)：各簇 medoid 代表性中心序列
# ============================================================
print("\n" + "=" * 70)
print("各簇代表性中心序列 (medoid)")
print("=" * 70)

medoid_indices = {}
for c in range(1, n_clusters + 1):
    idx = cluster_summary[c]['member_indices']
    if len(idx) == 1:
        medoid_indices[c] = idx[0]
    else:
        sub = om_distance_matrix[np.ix_(idx, idx)]
        mean_d = sub.sum(axis=1) / (len(idx) - 1)
        medoid_indices[c] = idx[int(np.argmin(mean_d))]

for c in range(1, n_clusters + 1):
    i = medoid_indices[c]
    a, t = journeys[i]
    seq = journey_sequences[journeys[i]]
    print(f"\n簇{c} medoid: {a}｜{t}")
    print(f"  序列长度: {len(seq)}")
    print(f"  情感序列: {seq[:120]}{'...' if len(seq) > 120 else ''}")
    print(f"  状态分布: {dict(Counter(seq).most_common())}")

medoid_rank_rows = []
for c in range(1, n_clusters + 1):
    idx = cluster_summary[c]['member_indices']
    if len(idx) == 1:
        continue
    sub = om_distance_matrix[np.ix_(idx, idx)]
    mean_d = sub.sum(axis=1) / (len(idx) - 1)
    order = np.argsort(mean_d)
    for rank_pos, pos in enumerate(order, start=1):
        gi = idx[pos]
        a, t = journeys[gi]
        medoid_rank_rows.append({
            '簇': c,
            '排名': rank_pos,
            '游记作者': a,
            '游记题名': t,
            '到簇内其他序列的平均OM距离': round(float(mean_d[pos]), 6),
            '序列长度': len(journey_sequences[journeys[gi]]),
        })
medoid_rank_df = pd.DataFrame(medoid_rank_rows)


# ============================================================
# 11. 补充证据 (2)：序列索引图（自适应画布大小）
# ============================================================
state_to_y = {s: k for k, s in enumerate(STATES)}
cmap = matplotlib.colors.ListedColormap(colors)

fig, axes = plt.subplots(n_rows, n_cols, figsize=(6 * n_cols, 6 * n_rows))
axes = axes.flatten()
for c in range(1, n_clusters + 1):
    ax = axes[c - 1]
    idx = sorted(cluster_summary[c]['member_indices'],
                 key=lambda i: len(journey_sequences[journeys[i]]))
    for row, i in enumerate(idx):
        seq = journey_sequences[journeys[i]]
        L = len(seq)
        if L == 0:
            continue
        xs = np.linspace(0, 1, L) if L > 1 else np.array([0.5])
        ys = [state_to_y[ch] for ch in seq]
        ax.scatter(xs, [row] * L, c=ys, cmap=cmap,
                   vmin=-0.5, vmax=7.5, s=10, marker='s')
    ax.set_yticks([])
    ax.set_xlabel('相对序列位置', fontsize=9)
    ax.set_title(f'{cluster_short_names[c]} ({len(idx)}篇)', fontsize=11, fontweight='bold')
    ax.set_ylim(-1, max(len(idx), 1))

handles = [plt.Line2D([0], [0], marker='s', color='w',
                      markerfacecolor=cmap(k), markersize=9,
                      label=f'{s} {reverse_emotion_map[s][:4]}')
           for k, s in enumerate(STATES)]
axes[n_clusters].legend(handles=handles, loc='center', fontsize=10, frameon=False)
axes[n_clusters].axis('off')

for i in range(n_clusters + 1, len(axes)):
    axes[i].axis('off')

plt.suptitle('各簇序列索引图（横轴=相对位置，纵轴=游记，颜色=情感状态）',
             fontsize=15, fontweight='bold', y=1.01)
plt.tight_layout()
plt.savefig('D:\\temp\\om\\om_sequence_index_plot.png', dpi=300, bbox_inches='tight')
plt.show()
print("✓ 序列索引图已保存")


# ============================================================
# 12. 补充证据 (3)：簇特异性转移矩阵（自适应画布大小）
# ============================================================
def cluster_transition_matrix(indices, states=STATES, smoothing=1e-9):
    K = len(states)
    M = np.zeros((K, K))
    for i in indices:
        seq = journey_sequences[journeys[i]]
        for x, y in zip(seq[:-1], seq[1:]):
            if x in states and y in states:
                M[states.index(x), states.index(y)] += 1
    row_sum = M.sum(axis=1, keepdims=True)
    P = (M + smoothing) / np.where(row_sum + smoothing * K == 0,
                                   1, row_sum + smoothing * K)
    return M, P


fig, axes = plt.subplots(n_rows, n_cols, figsize=(6 * n_cols, 6 * n_rows))
axes = axes.flatten()
cluster_transition = {}
for c in range(1, n_clusters + 1):
    ax = axes[c - 1]
    M, P = cluster_transition_matrix(cluster_summary[c]['member_indices'])
    cluster_transition[c] = {'M': M, 'P': P}

    im = ax.imshow(P, cmap='Blues', vmin=0, vmax=max(P.max(), 0.01))
    ax.set_xticks(range(8))
    ax.set_yticks(range(8))
    ax.set_xticklabels(STATES, fontsize=9)
    ax.set_yticklabels(STATES, fontsize=9)
    ax.set_xlabel('下一状态', fontsize=9)
    ax.set_ylabel('当前状态', fontsize=9)
    ax.set_title(f'{cluster_short_names[c]}\nP(b|a)', fontsize=10, fontweight='bold')
    for i in range(8):
        for j in range(8):
            if P[i, j] >= 0.10:
                ax.text(j, i, f'{P[i, j]:.2f}', ha='center', va='center',
                        fontsize=7,
                        color='white' if P[i, j] > 0.4 else 'black')
    plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)

for i in range(n_clusters, len(axes)):
    axes[i].axis('off')

plt.suptitle('各簇特异性情感转移概率矩阵（行归一化）',
             fontsize=15, fontweight='bold', y=1.01)
plt.tight_layout()
plt.savefig('D:\\temp\\om\\om_cluster_transition_matrices.png',
            dpi=300, bbox_inches='tight')
plt.show()
print("✓ 簇特异性转移矩阵已保存")


# ============================================================
# 13. n-gram 分析
# ============================================================
def extract_ngrams(sequence, n=3):
    return [sequence[i:i + n] for i in range(len(sequence) - n + 1)]


def find_common_patterns(member_keys, n=3, top_k=10):
    bag = []
    for key in member_keys:
        seq = journey_sequences[key]
        if len(seq) >= n:
            bag.extend(extract_ngrams(seq, n))
    return Counter(bag).most_common(top_k)


print("\n" + "=" * 80)
print("各簇典型情感序列模式 (3-gram)")
print("=" * 80)
for c in range(1, n_clusters + 1):
    members = cluster_summary[c]['members']
    patterns = find_common_patterns(members, n=3, top_k=8)
    denom = sum(max(len(journey_sequences[m]) - 2, 0) for m in members)
    print(f"\n【{cluster_short_names[c]}】")
    print(f"{'─' * 60}")
    for pattern, cnt in patterns:
        names = ' → '.join([reverse_emotion_map[ch] for ch in pattern])
        pct = cnt / denom * 100 if denom > 0 else 0
        print(f"  {pattern} | {names}")
        print(f"     出现{cnt}次，占该簇3-gram的{pct:.1f}%")


# ============================================================
# 14. 补充证据 (4)：时期 × 簇 列联表与检验（若数据含时期/年份字段）
# ============================================================
period_col = None
for candidate in ['时期', '历史时期', '阶段']:
    if candidate in df.columns:
        period_col = candidate
        break

has_year = '年份' in df.columns

period_test_result = None
period_contingency_df = None

if period_col is not None or has_year:
    from scipy.stats import chi2_contingency

    if period_col is None and has_year:
        df['_period'] = pd.cut(
            pd.to_numeric(df['年份'], errors='coerce'),
            bins=[1869, 1889, 1899, 1911],
            labels=['1870s-1880s', '1890s', '1900s-1910s'],
        )
        period_col = '_period'

    journey_period = {}
    for (author, title), g in df.groupby(['游记作者', '游记题名'], sort=False):
        vals = g[period_col].dropna()
        if len(vals) > 0:
            mode_vals = vals.mode()
            journey_period[(author, title)] = mode_vals.iloc[0]

    period_labels = sorted({v for v in journey_period.values()})
    cluster_labels = list(range(1, n_clusters + 1))
    contingency = np.zeros((len(period_labels), len(cluster_labels)), dtype=int)

    for i, key in enumerate(journeys):
        p = journey_period.get(key)
        if p in period_labels:
            contingency[period_labels.index(p), clusters[i] - 1] += 1

    period_contingency_df = pd.DataFrame(
        contingency,
        index=[str(p) for p in period_labels],
        columns=[f'簇{c}' for c in cluster_labels],
    )
    print("\n" + "=" * 80)
    print("时期 × 簇 列联表（描述性，需结合检验结果解读）")
    print("=" * 80)
    print(period_contingency_df)

    if contingency.sum() > 0 and contingency.shape[0] > 1 and contingency.shape[1] > 1:
        chi2, p_val, dof, expected = chi2_contingency(contingency)
        n_obs = contingency.sum()
        cramers_v = np.sqrt(chi2 / (n_obs * (min(contingency.shape) - 1))) \
            if min(contingency.shape) > 1 else float('nan')

        period_test_result = {
            'chi2': float(chi2),
            'p_value': float(p_val),
            'dof': int(dof),
            'min_expected': float(expected.min()),
            'cramers_v': float(cramers_v),
            'n_obs': int(n_obs),
        }
        print(f"\n卡方独立性检验: chi2={chi2:.4f}, df={dof}, p={p_val:.4f}")
        print(f"最小期望频数: {expected.min():.2f}")
        print(f"Cramér's V = {cramers_v:.4f}")
        if expected.min() < 5:
            print("⚠ 存在期望频数 < 5 的单元格，卡方近似可能不可靠。")
    else:
        print("⚠ 列联表维度不足，跳过卡方检验。")
else:
    print("\n⚠ 数据中没有可用的 '时期'/'历史时期'/'阶段'/'年份' 字段，"
          "跳过时期×簇检验。")


# ============================================================
# 15. 生成动态分析报告
# ============================================================
all_emotions = [ch for seq in journey_sequences.values() for ch in seq]
all_counts = Counter(all_emotions)
all_total = sum(all_counts.values())
overall_top2 = all_counts.most_common(2)

report = []
report.append("=" * 80)
report.append("        晚清域外游记情感序列相似性分析报告")
report.append("        ——基于最优匹配模型(Optimal Matching)的聚类研究")
report.append("=" * 80)
report.append("")

report.append("一、研究方法")
report.append("─" * 80)
report.append("")
report.append("1. 分析单元:")
report.append("   - 以 (游记作者, 游记题名) 为键构建独立序列，"
              "同一作者的不同游记不合并。")
report.append(f"   - 共得到 {len(journey_sequences)} 条游记情感序列。")
report.append("")
report.append("2. 模型选择: 最优匹配模型 (Optimal Matching, OM)")
report.append("   - 基于 Needleman-Wunsch 动态规划算法")
report.append("   - 通过编辑距离(替换/插入/删除)计算序列相似性")
report.append("")
report.append("3. 插入与删除成本:")
report.append(f"   - 插入成本 = {om.indel_cost:.2f}")
report.append(f"   - 删除成本 = {om.indel_cost:.2f}")
report.append("")
report.append("4. 替换成本矩阵(基于相邻情感转移频率，不使用情感语义分组):")
report.append("     N(a->b) : 所有序列中相邻出现 a 后紧跟 b 的频次")
report.append("     N(a->*) : 状态 a 作为前一状态的出转移总数")
report.append("     P(b|a)  = (N(a->b) + α) / (N(a->*) + α·K),  α=1.0, K=8")
report.append("     cost(a,b) = 2 - P(b|a) - P(a|b)   (a ≠ b)")
report.append("     cost(a,a) = 0")
report.append("")
report.append("5. 聚类方法: Ward 层次聚类法")
report.append(f"   - Cophenetic 相关系数: {coph_corr:.4f}")
report.append(f"   - 聚类数自动确定: 通过比较 2-10 类的轮廓系数，最优聚类数为 {n_clusters}")
report.append("")

report.append("二、聚类结果总览")
report.append("─" * 80)
report.append("")
report.append(f"根据实际计算，共识别出 {n_clusters} 类相似情感序列模式：")
report.append("")
report.append("┌────┬────────────────────────────────┬────────┬────────────────────────────────────────┐")
report.append("│ 簇 │ 类型名称（自动生成）           │ 游记数 │ 实际核心特征（前两位情感）             │")
report.append("├────┼────────────────────────────────┼────────┼────────────────────────────────────────┤")

for c in range(1, n_clusters + 1):
    counts = cluster_summary[c]['emotion_counts']
    total = cluster_summary[c]['total']
    top2 = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:2]
    if total > 0:
        feature = " + ".join([
            f"{code}({reverse_emotion_map[code]}){cnt / total * 100:.1f}%"
            for code, cnt in top2
        ])
    else:
        feature = "无有效情感记录"
        
    # 为了防止中文对齐问题，这里名字截断或补齐
    cname = cluster_short_names[c]
    cname = cname + " " * max(0, 30 - len(cname))
    feature = feature + " " * max(0, 38 - len(feature))
    
    report.append(
        f"│ {c:<2} │ {cname:<30} │ "
        f"{len(cluster_summary[c]['members']):<6} │ {feature:<38} │"
    )

report.append("└────┴────────────────────────────────┴────────┴────────────────────────────────────────┘")
report.append("")

report.append("三、各簇详细分析")
report.append("─" * 80)
for c in range(1, n_clusters + 1):
    counts = cluster_summary[c]['emotion_counts']
    total = cluster_summary[c]['total']
    avg_intra = cluster_summary[c]['avg_intra_distance']
    members = cluster_summary[c]['members']

    report.append("")
    report.append(f"【{cluster_short_names[c]}】")
    report.append("─" * 70)
    report.append(f"成员({len(members)}篇游记):")
    for m in members:
        report.append(f"  - {m[0]}｜{m[1]}")
    report.append("")
    report.append(f"簇内平均 OM 距离: {avg_intra:.4f}")
    report.append("")
    report.append("情感边际分布（仅描述构成）:")
    for code in STATES:
        cnt = counts.get(code, 0)
        pct = cnt / total * 100 if total > 0 else 0.0
        report.append(f"  {code} {reverse_emotion_map[code]:8s}: "
                      f"{pct:5.1f}% ({cnt:4d}次)")
    report.append("")

    i_medoid = medoid_indices[c]
    a_m, t_m = journeys[i_medoid]
    seq_m = journey_sequences[journeys[i_medoid]]
    report.append(f"代表性中心序列 (medoid): {a_m}｜{t_m}")
    report.append(f"  medoid 序列长度: {len(seq_m)}")
    report.append(f"  medoid 序列: {seq_m[:160]}{'...' if len(seq_m) > 160 else ''}")
    report.append("")

    patterns = find_common_patterns(members, n=3, top_k=5)
    denom = sum(max(len(journey_sequences[m]) - 2, 0) for m in members)
    report.append("典型 3-gram（附支持度）:")
    if patterns:
        for pattern, cnt in patterns:
            names = ' → '.join([reverse_emotion_map[ch][:4] for ch in pattern])
            pct = cnt / denom * 100 if denom > 0 else 0.0
            report.append(f"  {pattern} ({names}): {cnt}次，占该簇3-gram的{pct:.1f}%")
    else:
        report.append("  该簇没有足够长度的序列用于提取 3-gram。")
    report.append("")

report.append("")
report.append("四、核心发现（描述性，不含因果断言）")
report.append("─" * 80)
if all_total > 0:
    overall_desc = "，".join([
        f"{code}({reverse_emotion_map[code]}) {cnt / all_total * 100:.1f}%"
        for code, cnt in overall_top2
    ])
    report.append(f"1. 全部游记中占比最高的两类情感：{overall_desc}")
else:
    report.append("1. 当前数据没有有效情感记录。")
report.append("")

report.append("2. 各簇的实际主导情感与 medoid 概况：")
for c in range(1, n_clusters + 1):
    counts = cluster_summary[c]['emotion_counts']
    total = cluster_summary[c]['total']
    top2 = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:2]
    if total > 0:
        top2_desc = " + ".join([
            f"{code}({reverse_emotion_map[code]}){cnt / total * 100:.1f}%"
            for code, cnt in top2
        ])
    else:
        top2_desc = "无有效记录"
    i_medoid = medoid_indices[c]
    a_m, t_m = journeys[i_medoid]
    report.append(f"   【{cluster_short_names[c]}】{len(cluster_summary[c]['members'])}篇："
                  f"{top2_desc}；medoid = {a_m}｜{t_m}")
report.append("")

report.append("五、时期 × 簇 列联表与检验")
report.append("─" * 80)
if period_contingency_df is not None and period_test_result is not None:
    report.append("")
    report.append("时期 × 簇 列联表:")
    report.append(period_contingency_df.to_string())
    report.append("")
    report.append("卡方独立性检验:")
    report.append(f"  chi2 = {period_test_result['chi2']:.4f}")
    report.append(f"  df   = {period_test_result['dof']}")
    report.append(f"  p    = {period_test_result['p_value']:.4f}")
    report.append(f"  最小期望频数 = {period_test_result['min_expected']:.2f}")
    report.append(f"  Cramér's V   = {period_test_result['cramers_v']:.4f}")
    report.append("")
else:
    report.append("")
    report.append("数据中缺少可用的时期/年份字段，或列联表维度不足，未执行检验。")
    report.append("因此，本报告不提供历史演变结论。")
report.append("")

report.append("六、结论（描述性）")
report.append("─" * 80)
report.append("")
report.append(f"根据实际 OM 距离与 Ward 层次聚类结果，"
              f"晚清域外游记的情感序列在本样本中呈现 {n_clusters} 个簇：")
report.append("")
for c in range(1, n_clusters + 1):
    counts = cluster_summary[c]['emotion_counts']
    total = cluster_summary[c]['total']
    top2 = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:2]
    if total > 0:
        top2_desc = " + ".join([
            f"{code}({reverse_emotion_map[code]}){cnt / total * 100:.1f}%"
            for code, cnt in top2
        ])
    else:
        top2_desc = "无有效记录"
    i_medoid = medoid_indices[c]
    a_m, t_m = journeys[i_medoid]
    report.append(f"{c}. {cluster_short_names[c]}（{len(cluster_summary[c]['members'])}篇）："
                  f"主导边际情感为 {top2_desc}；medoid 为 {a_m}｜{t_m}。")
report.append("")
report.append("=" * 80)

report_text = "\n".join(report)
with open('D:\\temp\\om\\OM_analysis_report.txt', 'w', encoding='utf-8') as f:
    f.write(report_text)
print(report_text)
print("\n✓ 完整分析报告已保存至: D:\\temp\\om\\OM_analysis_report.txt")


# ============================================================
# 16. 导出所有结果到 Excel
# ============================================================
journey_cluster_df = pd.DataFrame({
    '游记作者': [j[0] for j in journeys],
    '游记题名': [j[1] for j in journeys],
    '所属簇': clusters,
    '簇类型': [cluster_short_names[c] for c in clusters],
    '序列长度': [len(journey_sequences[j]) for j in journeys],
    '记录数': [journey_details[j]['记录数'] for j in journeys],
    '情感序列': [journey_sequences[j] for j in journeys],
})

pair_df = pd.DataFrame(pair_results)

cluster_stats = []
for c in range(1, n_clusters + 1):
    counts = cluster_summary[c]['emotion_counts']
    total = cluster_summary[c]['total']
    for code in STATES:
        cnt = counts.get(code, 0)
        pct = cnt / total * 100 if total > 0 else 0
        cluster_stats.append({
            '簇': c,
            '簇名称': cluster_short_names[c],
            '游记数': len(cluster_summary[c]['members']),
            '情感编码': code,
            '情感名称': reverse_emotion_map[code],
            '出现次数': cnt,
            '百分比': round(pct, 2),
        })
cluster_stats_df = pd.DataFrame(cluster_stats)

cost_rows = []
for s1 in STATES:
    row = {'状态': s1, '名称': reverse_emotion_map[s1]}
    for s2 in STATES:
        row[s2] = round(om._get_cost(s1, s2), 4)
    row['出转移总数'] = state_out_totals[s1]
    cost_rows.append(row)
cost_df = pd.DataFrame(cost_rows)

medoid_df = pd.DataFrame([
    {
        '簇': c,
        'medoid作者': journeys[medoid_indices[c]][0],
        'medoid题名': journeys[medoid_indices[c]][1],
        '序列长度': len(journey_sequences[journeys[medoid_indices[c]]]),
        '情感序列': journey_sequences[journeys[medoid_indices[c]]],
    }
    for c in range(1, n_clusters + 1)
])

trans_rows = []
for c in range(1, n_clusters + 1):
    M = cluster_transition[c]['M']
    P = cluster_transition[c]['P']
    for i_a, a in enumerate(STATES):
        for i_b, b in enumerate(STATES):
            trans_rows.append({
                '簇': c,
                '当前状态': a,
                '下一状态': b,
                '转移次数': int(M[i_a, i_b]),
                '转移概率': round(float(P[i_a, i_b]), 6),
            })
trans_df = pd.DataFrame(trans_rows)

with pd.ExcelWriter('D:\\temp\\om\\OM_analysis_results.xlsx',
                    engine='openpyxl') as writer:
    journey_cluster_df.to_excel(writer, sheet_name='游记聚类结果', index=False)
    pair_df.to_excel(writer, sheet_name='两两距离矩阵', index=False)
    cluster_stats_df.to_excel(writer, sheet_name='各簇情感统计', index=False)
    cost_df.to_excel(writer, sheet_name='替换成本矩阵', index=False)
    medoid_df.to_excel(writer, sheet_name='簇medoid序列', index=False)
    medoid_rank_df.to_excel(writer, sheet_name='medoid排名', index=False)
    trans_df.to_excel(writer, sheet_name='簇特异性转移矩阵', index=False)
    if period_contingency_df is not None:
        period_contingency_df.to_excel(writer, sheet_name='时期×簇列联表')
    if period_test_result is not None:
        pd.DataFrame([period_test_result]).to_excel(
            writer, sheet_name='时期×簇检验', index=False)

print("\n✓ 分析结果已保存至: D:\\temp\\om\\OM_analysis_results.xlsx")


# ============================================================
# 17. 簇间平均距离热力图（自适应大小）
# ============================================================
inter_cluster_dist = np.zeros((n_clusters, n_clusters))
for c1 in range(1, n_clusters + 1):
    for c2 in range(1, n_clusters + 1):
        idx1 = cluster_summary[c1]['member_indices']
        idx2 = cluster_summary[c2]['member_indices']
        dists = [om_distance_matrix[i][j] for i in idx1 for j in idx2]
        inter_cluster_dist[c1 - 1][c2 - 1] = np.mean(dists) if dists else 0

fig_size = max(8, n_clusters * 1.5)
fig, ax = plt.subplots(figsize=(fig_size, fig_size))
im = ax.imshow(inter_cluster_dist, cmap='YlOrRd', aspect='auto')

short_labels = [f'{cluster_short_names[c].split(":")[0]}\n{cluster_short_names[c].split(":")[1].strip()[:6]}' 
                for c in range(1, n_clusters + 1)]

ax.set_xticks(range(n_clusters))
ax.set_yticks(range(n_clusters))
ax.set_xticklabels(short_labels, fontsize=10)
ax.set_yticklabels(short_labels, fontsize=10)

for i in range(n_clusters):
    for j in range(n_clusters):
        ax.text(j, i, f'{inter_cluster_dist[i, j]:.3f}',
                ha='center', va='center',
                color='black' if inter_cluster_dist[i, j] < 0.35 else 'white',
                fontsize=11, fontweight='bold')
ax.set_title('各簇间平均 OM 标准化距离热力图', fontsize=14,
             fontweight='bold', pad=20)
plt.colorbar(im, ax=ax, label='OM 标准化距离')
plt.tight_layout()
plt.savefig('D:\\temp\\om\\om_cluster_heatmap.png', dpi=300, bbox_inches='tight')
plt.show()
print("✓ 簇间距离热力图已保存")