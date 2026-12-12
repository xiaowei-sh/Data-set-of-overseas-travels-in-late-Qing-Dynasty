
# ============================================================
# 中文情感词语义聚类
# Sentence-BERT + UMAP + HDBSCAN
# 适用于约5000组中文情感词或情感短语
# ============================================================

import os
import re
import warnings
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
from umap import UMAP
import hdbscan

warnings.filterwarnings("ignore")

# ------------------------------------------------------------
# 1. 参数设置：根据自己的Excel修改
# ------------------------------------------------------------

INPUT_FILE = r"D:\\上外文件\\特藏与数字学术中心\\走向世界\\走向世界丛书续编1+2\\整理数据\\Landmarks.xlsx"
OUTPUT_FILE = r"D:\\上外文件\\特藏与数字学术中心\\走向世界\\走向世界丛书续编1+2\\整理数据\\情感词语义聚类结果.xlsx"

# Excel中的情感词列名称
WORD_COLUMN = "情感表达"

# Excel工作表名称或序号
SHEET_NAME = 0

# 中文语义模型
MODEL_NAME = "BAAI/bge-small-zh-v1.5"

# 聚类参数
MIN_CLUSTER_SIZE = 15
MIN_SAMPLES = 5

# UMAP参数
N_NEIGHBORS = 15
CLUSTER_DIMENSIONS = 10

# 是否绘制聚类图
DRAW_PLOT = True


# ------------------------------------------------------------
# 2. 读取Excel数据
# ------------------------------------------------------------

print("正在读取Excel文件...")

df = pd.read_excel(
    INPUT_FILE,
    sheet_name=SHEET_NAME
)

if WORD_COLUMN not in df.columns:
    raise ValueError(
        f"没有找到列：{WORD_COLUMN}，"
        f"当前Excel列名为：{list(df.columns)}"
    )

# 保留原始数据
df["原始行号"] = np.arange(2, len(df) + 2)

# 清洗情感词
def clean_word(x):
    if pd.isna(x):
        return ""
    x = str(x).strip()
    x = re.sub(r"\s+", "", x)
    return x

df["清洗后情感词"] = df[WORD_COLUMN].apply(clean_word)

# 去除空值
df_valid = df[df["清洗后情感词"] != ""].copy()

# 建立唯一词表
unique_words = df_valid["清洗后情感词"].drop_duplicates().tolist()

print(f"Excel原始记录数：{len(df)}")
print(f"有效记录数：{len(df_valid)}")
print(f"去重后词汇数：{len(unique_words)}")


# ------------------------------------------------------------
# 3. 使用Sentence-BERT生成语义向量
# ------------------------------------------------------------

print("\n正在加载中文语义模型...")

model = SentenceTransformer(MODEL_NAME)

print("正在生成情感词语义向量...")

embeddings = model.encode(
    unique_words,
    batch_size=64,
    show_progress_bar=True,
    normalize_embeddings=True,
    convert_to_numpy=True
)

print("语义向量维度：", embeddings.shape)


# ------------------------------------------------------------
# 4. UMAP降维：用于后续聚类
# ------------------------------------------------------------

print("\n正在进行UMAP降维...")

cluster_umap = UMAP(
    n_neighbors=N_NEIGHBORS,
    n_components=CLUSTER_DIMENSIONS,
    min_dist=0.0,
    metric="cosine",
    random_state=42
)

reduced_embeddings = cluster_umap.fit_transform(
    embeddings
)


# ------------------------------------------------------------
# 5. HDBSCAN语义聚类
# ------------------------------------------------------------

print("\n正在进行HDBSCAN语义聚类...")

clusterer = hdbscan.HDBSCAN(
    min_cluster_size=MIN_CLUSTER_SIZE,
    min_samples=MIN_SAMPLES,
    metric="euclidean",
    cluster_selection_method="eom",
    prediction_data=True
)

cluster_labels = clusterer.fit_predict(
    reduced_embeddings
)

# 聚类置信度（membership strength）
probabilities = clusterer.probabilities_

# 汇总聚类结果
n_clusters = len(set(cluster_labels)) - (
    1 if -1 in cluster_labels else 0
)

noise_count = np.sum(cluster_labels == -1)

print("\n聚类完成！")
print(f"识别出的语义类别数量：{n_clusters}")
print(f"未归类词汇数量：{noise_count}")
print(f"未归类比例：{noise_count / len(unique_words):.2%}")


# ------------------------------------------------------------
# 6. 计算每个类别的代表性词汇
# ------------------------------------------------------------

print("\n正在提取各类别代表性词汇...")

word_cluster_df = pd.DataFrame({
    "清洗后情感词": unique_words,
    "聚类编号": cluster_labels,
    "聚类置信度": probabilities
})

# 使用原始语义向量计算每个类别的中心
cluster_summary = []

for cluster_id in sorted(set(cluster_labels)):

    if cluster_id == -1:
        continue

    indices = np.where(cluster_labels == cluster_id)[0]

    cluster_vectors = embeddings[indices]

    # 计算语义中心
    center = cluster_vectors.mean(axis=0)

    # 计算各词与语义中心的余弦相似度
    similarities = cosine_similarity(
        cluster_vectors,
        center.reshape(1, -1)
    ).flatten()

    # 按照相似度排序
    sorted_indices = np.argsort(similarities)[::-1]

    # 选取最具代表性的前15个词
    top_words = [
        unique_words[indices[i]]
        for i in sorted_indices[:15]
    ]

    cluster_summary.append({
        "聚类编号": cluster_id,
        "词汇数量": len(indices),
        "代表性词汇": "、".join(top_words),
        "全部词汇": "、".join(
            [unique_words[i] for i in indices]
        )
    })

summary_df = pd.DataFrame(cluster_summary)


# ------------------------------------------------------------
# 7. 将聚类结果映射回原始Excel
# ------------------------------------------------------------

print("\n正在整理最终结果...")

result_df = df.merge(
    word_cluster_df,
    on="清洗后情感词",
    how="left"
)

result_df["聚类类别"] = result_df["聚类编号"].apply(
    lambda x: "未归类" if pd.isna(x)
    else f"类别_{int(x)}"
)

# 按聚类编号排序
result_df = result_df.sort_values(
    by="聚类编号",
    na_position="last"
)


# ------------------------------------------------------------
# 8. 生成二维UMAP可视化坐标
# ------------------------------------------------------------

print("\n正在生成二维聚类可视化...")

visual_umap = UMAP(
    n_neighbors=N_NEIGHBORS,
    n_components=2,
    min_dist=0.1,
    metric="cosine",
    random_state=42
)

visual_coordinates = visual_umap.fit_transform(
    embeddings
)

visual_df = pd.DataFrame({
    "情感词": unique_words,
    "聚类编号": cluster_labels,
    "UMAP_1": visual_coordinates[:, 0],
    "UMAP_2": visual_coordinates[:, 1]
})

# 绘制二维散点图
if DRAW_PLOT:

    plt.figure(figsize=(13, 10))

    for cluster_id in sorted(set(cluster_labels)):

        mask = cluster_labels == cluster_id

        if cluster_id == -1:
            plt.scatter(
                visual_coordinates[mask, 0],
                visual_coordinates[mask, 1],
                s=12,
                alpha=0.3,
                label="Noise"
            )
        else:
            plt.scatter(
                visual_coordinates[mask, 0],
                visual_coordinates[mask, 1],
                s=18,
                alpha=0.7,
                label=f"Cluster {cluster_id}"
            )

    plt.title("Semantic Clustering of Chinese Emotion Words")
    plt.xlabel("UMAP Dimension 1")
    plt.ylabel("UMAP Dimension 2")

    plt.legend(
        bbox_to_anchor=(1.02, 1),
        loc="upper left",
        fontsize=8
    )

    plt.tight_layout()

    plot_path = os.path.splitext(OUTPUT_FILE)[0] + "_聚类可视化.png"

    plt.savefig(
        plot_path,
        dpi=300,
        bbox_inches="tight"
    )

    plt.show()


# ------------------------------------------------------------
# 9. 输出Excel文件
# ------------------------------------------------------------

print("\n正在保存Excel结果...")

with pd.ExcelWriter(
    OUTPUT_FILE,
    engine="openpyxl"
) as writer:

    # 工作表1：所有原始词汇的聚类结果
    result_df.to_excel(
        writer,
        sheet_name="全部词汇聚类结果",
        index=False
    )

    # 工作表2：各类别代表词及全部词汇
    summary_df.to_excel(
        writer,
        sheet_name="类别汇总",
        index=False
    )

    # 工作表3：二维可视化数据
    visual_df.to_excel(
        writer,
        sheet_name="UMAP坐标",
        index=False
    )

    # 工作表4：噪声词
    noise_df = word_cluster_df[
        word_cluster_df["聚类编号"] == -1
    ]

    noise_df.to_excel(
        writer,
        sheet_name="未归类词汇",
        index=False
    )

print("\n===================================")
print("情感词语义聚类全部完成！")
print("输出文件：", OUTPUT_FILE)
print("语义类别数量：", n_clusters)
print("未归类词汇数量：", noise_count)
print("===================================")
