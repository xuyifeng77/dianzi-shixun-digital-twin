# 四目边缘 · 实验室数字孪生 — 中期检查（2026-12-01）

5 页，汇报人 A（架构与协议）。用于电子训练与创新制作（实训）中期检查。

- 在线幻灯片：https://my.feishu.cn/slides/VbGwsuUuQlM8ZBdu7jpcSkfJnIg
- 本地备份：`四目边缘-中期检查-2026-12-01.pptx`
- 事实底稿：`references.json`

## 页面

1. 封面：一句话方案 + 五层定位
2. 为什么做：三个失效 → 五层架构
3. 做到哪：五项交付物状态（契约 / 固件 / 桥接 / 清洗 / exp1）
4. 代价多少：exp1 α vs β，N=1/2，约 2,431 倍
5. 还差什么：四处硬缺口 + 12-01 → 12-07 排期

## 源文件与重出

- `p1-封面.xml` … `p5-排期.xml`：每页完整 XML，坐标按 960×540 画布。
- 在线更新：`lark-cli slides +update-slide --no-lint --presentation <xml_presentation_id> --slide-id <slide_id> --content @./pN-*.xml`
- 导出 PPTX：`lark-cli drive +export --url <slides_url> --file-extension pptx --file-name 四目边缘-中期检查-2026-12-01 --output-dir . --overwrite`
- `_preview/`：本地目检用 PNG，不入库。

## 口径

- exp1 取 D 的组级中位数；α N=2、β N=2 均为两节点合计；比值 2,081,240 ÷ 856 = 2,431.355…，标题写“约 2,400 倍”，数字块写“×2,431”。
- 契约状态：应签 14 · 已签 9 · 未落笔 5；契约 1 v1.2 由 C 补。
- 未采集项不拿 mock 顶：实验二/三统一写“未采集”。
