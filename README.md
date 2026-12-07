# TeleAgent 概率论课程助手

面向已学微积分的大学生，支持按章梳理知识、生成带解析的专题练习，以及根据学生原解诊断错误。每项功能交付一个可用现代浏览器直接打开的独立 HTML 文件，公式、样式和正文可离线阅读。课程从随机事件与概率覆盖到大数定律和中心极限定理。

- [技能指令与调用示例](skills/probability-theory/SKILL.md)
- [六章课程范围](skills/probability-theory/references/course-scope.md)
- [备用前端资源](backup/frontend/)保留原界面源码、构建产物及许可说明，独立于技能包。

## 打包

在仓库根目录运行以下命令，生成供 TeleAgent 提交的 ZIP。

```sh
python3 -m zipfile -c output/probability-theory.zip skills/probability-theory
```

ZIP 顶层目录应为 `probability-theory/`。发布前核对作者、平台分类和版本号。[TeleAgent 开发规范](https://www.teleai.com.cn/doc/mdLThR3zYoV5LU61gutp/x21KIBKuMCayc9lhK0gW)
