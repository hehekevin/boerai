# 通道/范围/比例尺规则
## 1. 元数据优先级
同名JSON（pixel_size_um/bit_depth/channels）> TIFF OME-XML（PhysicalSizeX/Unit）> figure.json 缺省值。来源写入 figure_info。
## 2. 通道绑定
figure.json samples[].channels 顺序 ↔ TIFF 页序；名称缺失用 Ch1..N 并在 info 标注 channel_name_inferred=true。
## 3. 显示范围
同一通道跨样品统一 min/max（16位原始值），线性映射到 0-255；禁止逐样品自适应。
## 4. 比例尺
bar_px = bar_um / pixel_size_um；bar_um 取 [1,2,5,10,20,50,100,200,500] 中 ≤ 配置目标且 bar_px ≤ 图宽一半的最大值；缺 pixel_size_um 不绘制并 warning。
## 5. 布局
行=样品，列=通道+Merge（多通道才有 Merge 列）；等比缩放 meet；标签为可编辑 text。
## 6. 禁止项
裁剪视野、非等比拉伸、生图模型重绘/篡改结构、逐样品归一化。
