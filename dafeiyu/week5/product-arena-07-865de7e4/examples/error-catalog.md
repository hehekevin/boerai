# 编译错误→修法样例（error-catalog.md）

## 日志片段
```
! Undefined control sequence.
l.5 \foo
! LaTeX Error: File nonexist.sty not found.
LaTeX Warning: Reference sec:nonexist on page 1 undefined
Rerun to get cross-references right.
```

## latex_audit 输出（节选）
```json
{"compile":{"verdict":"compile_fail","needs_rerun":true,"errors":[
  {"cause":"undefined_command","line":5,"source_line":"\\foo","fix":"补 usepackage 或修正命令名"},
  {"cause":"missing_file","fix":"补文件或修正路径"},
  {"cause":"undefined_ref","key":"sec:nonexist","fix":"补 label 或修正 key；需两轮编译"}]}}
```

## 源码审计（同一次运行）
```json
{"audit_issues":[
  {"type":"ref_without_label","key":"sec:nonexist","action":"补 label"},
  {"type":"cite_without_bibentry","key":"missing","action":"补 bib 条目或修正 key"},
  {"type":"table_column_mismatch","table":1,"row":1,"expected_cols":2,"got":3}],
 "structure":{"n_sections":1,"n_tables":1}}
```

## 修法顺序
1. 先修 undefined command / missing file（否则后续错误是连锁）
2. 再修表格列数 / 括号配对
3. 最后补 label/bib 并跑两轮编译
