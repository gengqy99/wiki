# 热记忆缓存 (Hot Context)

> 每次 `ingest` / `promote` / `lint` 结束后滚动覆写，硬性上限 **≤500 词且 ≤80 行**，供新会话低 Token 秒级恢复上下文。

## 近期活跃线程 (Active Threads)
- 框架 Stage 4 全套确定性护栏、可视化工作台与本地混合检索就绪，等待首批原始资料投入 `raw/inbox/`。

## 待审与争议队列 (Review & Disputed)
- 当前无 `review_needed: true` 或 `status: disputed` 页面。

## 最近触达簇 (Recently Touched)
- 无（空库就绪态）。

## 下一步待探问题 (Open Questions)
- 选定第一篇真实参考资料执行端到端 `wiki-ingest` 实战验证。
