# Archived frontend notices

## Web workspace dependencies

The React frontend uses React/React DOM, Radix UI, Tailwind CSS, Lucide,
class-variance-authority, clsx and tailwind-merge, including their runtime
transitive dependencies. Button and Sheet components adapt the shadcn/ui patterns.
The bundled runtime license texts and attributions are collected in
[THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt); retain this
file when redistributing frontend builds. Build/test tools retain their own
package license terms.

## Interface font

The frontend bundles the maintainer-provided **HYGuoTuChuangXinShanHaiJing 75J**
(汉仪国图创新山海经 75简) font, loaded from the app so users do not need to install it.
The original font is kept at
`src/assets/fonts/HYGuoTuChuangXinShanHaiJing75J.ttf`; frontend builds
include a copy under `dist/assets/`.

Copyright (C) 2025 Beijing Hanyi Innovation Technology Co.,Ltd.
This font is proprietary and is **not** covered by the project's MIT License.
Its embedded license notice directs users to
[Hanyi's license terms](http://hanyi.com.cn/law.php). Web embedding and
redistribution require the corresponding permission from the rights holder;
this project does not grant any additional font rights. Retain this notice
when distributing the interface.
