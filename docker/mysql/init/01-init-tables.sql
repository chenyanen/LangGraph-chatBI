-- ============================================================
-- IQS - 智能问数系统 数据库初始化脚本
-- 自动生成，请勿手动编辑
-- ============================================================

SET NAMES utf8mb4;
SET CHARACTER SET utf8mb4;

USE icing;


CREATE TABLE `deicing_equipment` ( 
  `id` BIGINT AUTO_INCREMENT NOT NULL COMMENT '主键ID' ,
  `branch_company` VARCHAR(100) NULL COMMENT '分子公司' ,
  `region` VARCHAR(100) NULL COMMENT '地区' ,
  `maintenance_unit` VARCHAR(100) NULL COMMENT '运维单位' ,
  `bureau_code` VARCHAR(100) NULL COMMENT '局编码' ,
  `installation_location` VARCHAR(200) NULL COMMENT '安装地点(存放站)' ,
  `equipment_asset_number` VARCHAR(200) NULL COMMENT '融冰装置资产编号' ,
  `one_key_control` VARCHAR(200) NULL COMMENT '是否具备一键顺控' ,
  `equipment_type` VARCHAR(50) NULL COMMENT '装置类型' ,
  `voltage_level` VARCHAR(50) NULL COMMENT '电压等级' ,
  `voltage_level_num` INT NULL COMMENT '电压等级数字' ,
  `mobile_station_sharing` VARCHAR(200) NULL COMMENT '移动式融冰装置可共同使用的变电站' ,
  `rated_capacity` DECIMAL(10,2) NULL COMMENT '额定容量(MW)' ,
  `rated_current` VARCHAR(100) NULL COMMENT '额定电流(A)' ,
  `output_voltage` VARCHAR(100) NULL COMMENT '输出电压(±kV)' ,
  `pulse_number` VARCHAR(50) NULL COMMENT '脉动数' ,
  `deicing_range` VARCHAR(200) NULL COMMENT '融冰范围' ,
  `connection_voltage_level` VARCHAR(50) NULL COMMENT '接入电压等级' ,
  `has_dedicated_rectifier` VARCHAR(10) NULL COMMENT '是否带专用整流变' ,
  `manufacturer` VARCHAR(100) NULL COMMENT '生产厂家' ,
  `model` VARCHAR(100) NULL COMMENT '型号' ,
  `commissioning_date` DATE NULL COMMENT '投入使用日期' ,
  `equipment_status` VARCHAR(200) NULL COMMENT '设备状况' ,
  `winter_2025_test_plan` VARCHAR(200) NULL COMMENT '2025年冬试验情况或计划' ,
  `defect_description` VARCHAR(200) NULL COMMENT '存在缺陷或问题描述' ,
  `manufacturer_evaluation` VARCHAR(200) NULL COMMENT '对该制造商该型号设备的评价' ,
  `create_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '创建时间' ,
  `update_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '更新时间' ,
   PRIMARY KEY (`id`)
)
ENGINE = InnoDB
COMMENT = '融冰装置信息表';
CREATE INDEX `idx_equipment_type` 
ON `deicing_equipment` (
  `equipment_type` ASC
);
CREATE INDEX `idx_maintenance_unit` 
ON `deicing_equipment` (
  `maintenance_unit` ASC
);
CREATE INDEX `idx_voltage_level` 
ON `deicing_equipment` (
  `voltage_level` ASC
);
CREATE INDEX `idx_deicing_equipment_voltage_level_num` 
ON `deicing_equipment` (
  `voltage_level_num` ASC
);
CREATE TABLE `deicing_line_list` ( 
  `id` BIGINT AUTO_INCREMENT NOT NULL COMMENT '主键ID' ,
  `branch_company` VARCHAR(100) NULL COMMENT '分子公司' ,
  `maintenance_unit` VARCHAR(100) NULL COMMENT '运维单位' ,
  `bureau_code` VARCHAR(100) NULL COMMENT '局编码' ,
  `line_name` VARCHAR(200) NULL COMMENT '线路名称' ,
  `line_name_new` VARCHAR(200) NULL COMMENT '清洗后线路名称' ,
  `remarks` VARCHAR(500) NULL COMMENT '备注（串接融冰填写串接方式）' ,
  `voltage_level` VARCHAR(50) NULL COMMENT '电压等级' ,
  `voltage_level_num` INT NULL COMMENT '电压等级数字' ,
  `phase_type` VARCHAR(100) NULL COMMENT '相别' ,
  `deicing_scope` VARCHAR(200) NULL COMMENT '可融冰范围' ,
  `deicing_method` VARCHAR(50) NULL COMMENT '融冰方式' ,
  `equipment_type` VARCHAR(200) NULL COMMENT '融冰装置类型' ,
  `deicing_station` VARCHAR(200) NULL COMMENT '融冰装置所在站' ,
  `one_key_control` VARCHAR(200) NULL COMMENT '融冰站点是否具备一键顺控' ,
  `work_mode` VARCHAR(100) NULL COMMENT '融冰/调度工作组模式' ,
  `backup_deicing_station` VARCHAR(200) NULL COMMENT '备用融冰装置站点' ,
  `additional_remarks` VARCHAR(500) NULL COMMENT '备注' ,
  `create_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '创建时间' ,
  `update_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '更新时间' ,
   PRIMARY KEY (`id`),
  CONSTRAINT `idx_line_name_new` UNIQUE (`line_name_new`),
  CONSTRAINT `idx_line_name` UNIQUE (`line_name`)
)
ENGINE = InnoDB
COMMENT = '可融冰线路清单表';
CREATE INDEX `idx_deicing_line_list_voltage_level_num` 
ON `deicing_line_list` (
  `voltage_level_num` ASC
);
CREATE INDEX `idx_voltage_level` 
ON `deicing_line_list` (
  `voltage_level` ASC
);
CREATE INDEX `idx_maintenance_unit` 
ON `deicing_line_list` (
  `maintenance_unit` ASC
);
CREATE INDEX `idx_deicing_bureau_code` 
ON `deicing_line_list` (
  `bureau_code` ASC
);
CREATE TABLE `deicing_operation_records` ( 
  `id` BIGINT AUTO_INCREMENT NOT NULL COMMENT '主键ID' ,
  `year` VARCHAR(20) NULL COMMENT '年份' ,
  `company` VARCHAR(50) NULL COMMENT '所属公司' ,
  `bureau` VARCHAR(50) NULL COMMENT '所属局' ,
  `bureau_code` VARCHAR(100) NULL COMMENT '局编码' ,
  `voltage_level` VARCHAR(20) NULL COMMENT '电压等级' ,
  `voltage_level_num` INT NULL COMMENT '电压等级数字' ,
  `line_name` VARCHAR(100) NULL COMMENT '线路名称' ,
  `line_name_new` VARCHAR(100) NULL COMMENT '清洗后的线路名称' ,
  `phase_type` VARCHAR(50) NULL COMMENT '相别' ,
  `deicing_section` VARCHAR(100) NULL COMMENT '融冰区段' ,
  `deicing_connection_mode` VARCHAR(500) NULL COMMENT '融冰接线方式' ,
  `deicing_device_type` VARCHAR(50) NULL COMMENT '融冰装置类型' ,
  `deicing_device_location` VARCHAR(100) NULL COMMENT '融冰装置地点' ,
  `deicing_method` VARCHAR(50) NULL COMMENT '融除冰方式' ,
  `deicing_progress` VARCHAR(50) NULL COMMENT '融除冰进展' ,
  `deicing_effect` VARCHAR(50) NULL COMMENT '融除冰效果' ,
  `max_ice_thickness_ratio` DECIMAL(5,2) NULL COMMENT '最大覆冰比值' ,
  `company_application_time` DATETIME NULL COMMENT '向公司申请时刻' ,
  `company_approval_time` DATETIME NULL COMMENT '公司批复时刻' ,
  `dispatch_application_time` DATETIME NULL COMMENT '向调度申请时刻' ,
  `dispatch_approval_time` DATETIME NULL COMMENT '调度批复时刻' ,
  `line_maintenance_time` DATETIME NULL COMMENT '线路转检修状态时刻' ,
  `dispatch_control_transfer_time` DATETIME NULL COMMENT '移交调度操作权时刻' ,
  `specified_deicing_current` VARCHAR(100) NULL COMMENT '指定融冰电流' ,
  `connection_command_time` DATETIME NULL COMMENT '下达接线命令时刻' ,
  `connection_completion_time` DATETIME NULL COMMENT '接线结束时刻' ,
  `deicing_current_ramp_time` INT NULL COMMENT '融冰升流时间(分钟)' ,
  `deicing_end_time` DATETIME NULL COMMENT '融冰结束时刻' ,
  `disconnection_command_time` DATETIME NULL COMMENT '下达拆线命令时刻' ,
  `disconnection_completion_time` DATETIME NULL COMMENT '完成拆线时刻' ,
  `dispatch_control_recovery_time` DATETIME NULL COMMENT '收回调度操作权时刻' ,
  `line_power_restoration_time` DATETIME NULL COMMENT '恢复线路送电时刻' ,
  `reason` VARCHAR(2000) NULL COMMENT '原因' ,
  `no_deicing_fault_situation` VARCHAR(500) NULL COMMENT '未融冰引起故障情况（填无或具体情况）' ,
  `other_description` VARCHAR(1000) NULL COMMENT '其他情况说明' ,
  `remarks` VARCHAR(1000) NULL COMMENT '备注' ,
  `create_time` DATETIME NULL COMMENT '创建时间' ,
  `update_time` DATETIME NULL COMMENT '更新时间' ,
   PRIMARY KEY (`id`),
  CONSTRAINT `idx_line_name` UNIQUE (`line_name`)
)
ENGINE = InnoDB
COMMENT = '融冰操作记录表';
CREATE INDEX `idx_voltage_level` 
ON `deicing_operation_records` (
  `voltage_level` ASC
);
CREATE INDEX `idx_company_bureau` 
ON `deicing_operation_records` (
  `company` ASC,
  `bureau` ASC
);
CREATE INDEX `idx_deicing_operation_records_voltage_level_num` 
ON `deicing_operation_records` (
  `voltage_level_num` ASC
);
CREATE TABLE `deicing_threshold_list` ( 
  `id` VARCHAR(200) NOT NULL COMMENT '主键ID' ,
  `company` VARCHAR(200) NULL COMMENT '二级单位' ,
  `bureau` VARCHAR(200) NULL COMMENT '三级单位' ,
  `bureau_code` VARCHAR(32) NULL COMMENT '三级单位code' ,
  `line_name` VARCHAR(400) NULL COMMENT '线路名称' ,
  `line_name_new` VARCHAR(400) NULL COMMENT '清洗后的线路名称' ,
  `voltage_level` VARCHAR(128) NULL COMMENT '电压等级' ,
  `voltage_level_num` INT NULL COMMENT '电压等级数字' ,
  `phase_type` VARCHAR(100) NULL COMMENT '相别' ,
  `deicing_threshold` DECIMAL(18,2) NULL COMMENT '建议融冰启动阈值' ,
  `pole_range` TEXT NULL COMMENT '杆塔编号' ,
  `pole_range_min` VARCHAR(100) NULL COMMENT '杆塔编号最小值' ,
  `pole_range_max` VARCHAR(100) NULL COMMENT '杆塔编号最大值' ,
  `design_ice_thickness` TEXT NULL COMMENT '设计冰厚mm' ,
  `ice_zone_level` TEXT NULL COMMENT '冰区等级mm' ,
  `hist_max_ice_thickness` TEXT NULL COMMENT '历史最大覆冰厚度mm' ,
  `hist_max_ice_speed` VARCHAR(1000) NULL COMMENT '历史最大覆冰速率mm/小时' ,
  `hist_ice_damage_flag` TEXT NULL COMMENT '历史覆冰受损情况' ,
  `hist_trip_flag` TEXT NULL COMMENT '历史覆冰跳闸情况' ,
  `deicing_operation_hours` VARCHAR(1000) NULL COMMENT '融冰操作时间(小时)' ,
  `deicing_method` TEXT NULL COMMENT '融冰方式:直接融冰/串接融冰' ,
  `priority_level` TEXT NULL COMMENT '排队及优先级情况' ,
  `max_ice_ratio_before_deicing` VARCHAR(2000) NULL COMMENT '历史融冰升流前最大覆冰比值' ,
  `power_supply_risk_level` VARCHAR(100) NULL COMMENT '电力保供风险' ,
  `rescue_capability` VARCHAR(1000) NULL COMMENT '应急抢险能力' ,
  `special_notes` VARCHAR(4000) NULL COMMENT '其他需说明的情况' ,
  `create_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '创建时间' ,
  `update_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '更新时间' ,
   PRIMARY KEY (`id`),
  CONSTRAINT `idx_line_name_new` UNIQUE (`line_name_new`),
  CONSTRAINT `idx_line_name` UNIQUE (`line_name`)
)
ENGINE = InnoDB
COMMENT = '线路覆冰阈值清单表';
CREATE INDEX `idx_line_name_bureau_code` 
ON `deicing_threshold_list` (
  `line_name` ASC,
  `bureau_code` ASC
);
CREATE INDEX `idx_bureau_code` 
ON `deicing_threshold_list` (
  `bureau_code` ASC
);
CREATE INDEX `idx_bureau_phase` 
ON `deicing_threshold_list` (
  `bureau_code` ASC,
  `phase_type` ASC,
  `line_name` ASC
);
CREATE INDEX `idx_deicing_threshold_list_voltage_level_num` 
ON `deicing_threshold_list` (
  `voltage_level_num` ASC
);
CREATE INDEX `idx_line_bureau` 
ON `deicing_threshold_list` (
  `line_name` ASC,
  `bureau_code` ASC,
  `pole_range_min` ASC,
  `pole_range_max` ASC
);
CREATE TABLE `ice_melting_work` ( 
  `id` VARCHAR(60) NOT NULL COMMENT '主键' ,
  `line_id` VARCHAR(100) NULL COMMENT '线路ID' ,
  `line_name` VARCHAR(200) NULL COMMENT '线路名称' ,
  `line_name_new` VARCHAR(200) NULL COMMENT '清洗后的线路名称' ,
  `meltice_type` TINYINT NULL COMMENT '融冰类型0=导线，1=地线（全线），2=地线（分段）' ,
  `meltice_pack` JSON NULL COMMENT '融冰区段数组类型字符串' ,
  `step1_time` DATETIME NULL COMMENT '阶段1向调度申请融冰完成时间' ,
  `step1_estimate_time` DATETIME NULL COMMENT '阶段1向调度申请融冰预计完成时间' ,
  `step1_remark` TEXT NULL COMMENT '阶段1备注' ,
  `step1_status` TINYINT NULL COMMENT '阶段1状态：0=未完成，1=完成' ,
  `step2_time` DATETIME NULL COMMENT '阶段2调度批复融冰完成时间' ,
  `step2_estimate_time` DATETIME NULL COMMENT '阶段2调度批复融冰预计完成时间' ,
  `step2_remark` TEXT NULL COMMENT '阶段2备注' ,
  `step2_status` TINYINT NULL COMMENT '阶段2状态：0=未完成，1=完成' ,
  `step3_time` DATETIME NULL COMMENT '阶段3线路转检修完成时间' ,
  `step3_estimate_time` DATETIME NULL COMMENT '阶段3线路转检修预计完成时间' ,
  `step3_remark` TEXT NULL COMMENT '阶段3备注' ,
  `step3_status` TINYINT NULL COMMENT '阶段3状态：0=未完成，1=完成' ,
  `step4_time` DATETIME NULL COMMENT '阶段4完成接线完成时间' ,
  `step4_estimate_time` DATETIME NULL COMMENT '阶段4完成接线预计完成时间' ,
  `step4_remark` TEXT NULL COMMENT '阶段4备注' ,
  `step4_status` TINYINT NULL COMMENT '阶段4状态：0=未完成，1=完成' ,
  `step5_time` DATETIME NULL COMMENT '阶段5融冰升流完成时间' ,
  `step5_estimate_time` DATETIME NULL COMMENT '阶段5融冰升流预计完成时间' ,
  `step5_remark` TEXT NULL COMMENT '阶段5备注' ,
  `step5_status` TINYINT NULL COMMENT '阶段5状态：0=未完成，1=完成' ,
  `step6_time` DATETIME NULL COMMENT '阶段6完成拆线完成时间' ,
  `step6_estimate_time` DATETIME NULL COMMENT '阶段6完成拆线预计完成时间' ,
  `step6_remark` TEXT NULL COMMENT '阶段6备注' ,
  `step6_status` TINYINT NULL COMMENT '阶段6状态：0=未完成，1=完成' ,
  `create_time` DATETIME NULL COMMENT '创建时间' ,
  `update_time` DATETIME NULL COMMENT '修改时间' ,
  `delete_flag` TINYINT NULL COMMENT '是否删除，0=未删除，1=已删除' ,
  `bs_id` VARCHAR(100) NULL COMMENT '监测终端' ,
  `tower_id` VARCHAR(100) NULL COMMENT '杆塔号' ,
  `tower_name` VARCHAR(100) NULL COMMENT '杆塔名称' ,
  `rec_ice_height` VARCHAR(100) NULL COMMENT '覆冰厚度(mm)' ,
  `ice_ratio` VARCHAR(100) NULL COMMENT '覆冰比值' ,
  `rec_update_time` DATETIME NULL COMMENT '监测时间' ,
  `voltage_level` VARCHAR(20) NULL COMMENT '电压等级' ,
  `voltage_level_num` INT NULL COMMENT '电压等级数字' ,
  `melting_device` VARCHAR(100) NULL COMMENT '融冰装置' ,
  `total_ice_height` VARCHAR(100) NULL COMMENT '本轮累计覆冰' ,
  `area_name` VARCHAR(100) NULL COMMENT '地区' ,
  `rec_temperature` VARCHAR(100) NULL COMMENT '温度' ,
  `rec_humidity` VARCHAR(100) NULL COMMENT '湿度' ,
  `rec_maxpull_new` VARCHAR(100) NULL COMMENT '最新拉力' ,
  `maxpull_ratio` VARCHAR(100) NULL COMMENT '拉力倍数' ,
  `meltice_range` VARCHAR(100) NULL COMMENT '可融冰范围' ,
  `substation_name` VARCHAR(200) NULL COMMENT '融冰装置安装站点' ,
  `phase` VARCHAR(100) NULL COMMENT '相位' ,
  `design_ice_thickness` VARCHAR(100) NULL COMMENT '设计冰厚' ,
  `rec_ice_speed` VARCHAR(100) NULL COMMENT '覆冰速率' ,
  `pulling` VARCHAR(100) NULL COMMENT '基准拉力' ,
  `province_code` VARCHAR(100) NULL COMMENT '省编码' ,
  `province_name` VARCHAR(100) NULL COMMENT '省名称' ,
  `bureau_code` VARCHAR(100) NULL COMMENT '局编码' ,
  `bureau_name` VARCHAR(100) NULL COMMENT '局名称' ,
   PRIMARY KEY (`id`),
  CONSTRAINT `idx_line_name` UNIQUE (`line_name`)
)
ENGINE = InnoDB
COMMENT = '融冰填报表';
CREATE INDEX `idx_bureau_code` 
ON `ice_melting_work` (
  `bureau_code` ASC
);
CREATE INDEX `idx_ice_melting_work_voltage_level_num` 
ON `ice_melting_work` (
  `voltage_level_num` ASC
);
CREATE INDEX `idx_rec_update_time` 
ON `ice_melting_work` (
  `rec_update_time` ASC
);
CREATE INDEX `idx_voltage_level` 
ON `ice_melting_work` (
  `voltage_level` ASC
);
CREATE TABLE `icing_admin_code_mapping` ( 
  `id` BIGINT AUTO_INCREMENT NOT NULL COMMENT '主键ID' ,
  `admin_code` VARCHAR(20) NOT NULL COMMENT '行政区划编码' ,
  `admin_name` VARCHAR(200) NOT NULL COMMENT '行政区划名称' ,
  `create_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '创建时间' ,
  `update_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '更新时间' ,
   PRIMARY KEY (`id`)
)
ENGINE = InnoDB
COMMENT = '地市编码映射表';
CREATE INDEX `idx_admin_name` 
ON `icing_admin_code_mapping` (
  `admin_name` ASC
);
CREATE INDEX `idx_admin_code` 
ON `icing_admin_code_mapping` (
  `admin_code` ASC
);
CREATE TABLE `icing_forecast_data` ( 
  `id` VARCHAR(36) NOT NULL COMMENT 'ID' ,
  `station_no` VARCHAR(20) NULL COMMENT '站号' ,
  `province_name` VARCHAR(50) NULL COMMENT '省名称' ,
  `city_name` VARCHAR(50) NULL COMMENT '市名称' ,
  `county_name` VARCHAR(50) NULL COMMENT '县区名称' ,
  `lon` DECIMAL(10,6) NULL COMMENT '经度' ,
  `lat` DECIMAL(10,6) NULL COMMENT '纬度' ,
  `weather` VARCHAR(50) NULL COMMENT '天气现象' ,
  `temperature_max` DECIMAL(5,2) NULL COMMENT '最高温度' ,
  `temperature_min` DECIMAL(5,2) NULL COMMENT '最低温度' ,
  `icing_degree` VARCHAR(20) NULL COMMENT '覆冰程度：无覆冰，轻度、中度、重度' ,
  `data_time` DATETIME NULL COMMENT '数据时间' ,
  `batch_id` VARCHAR(20) NULL COMMENT '批次号' ,
   PRIMARY KEY (`id`)
)
ENGINE = InnoDB
COMMENT = '中长期覆冰预测数据表';
CREATE TABLE `icing_power_lines` ( 
  `id` INT AUTO_INCREMENT NOT NULL COMMENT 'ID' ,
  `line_name` VARCHAR(255) NOT NULL COMMENT '线路名称' ,
   PRIMARY KEY (`id`),
  CONSTRAINT `idx_line_name` UNIQUE (`line_name`)
)
ENGINE = InnoDB
COMMENT = '线路名称表';
CREATE TABLE `icing_rate_alarm` ( 
  `alert_id` VARCHAR(50) NOT NULL COMMENT '告警主键' ,
  `monitoring_time` DATETIME NULL COMMENT '告警监测时间' ,
  `time_code` VARCHAR(100) NULL COMMENT '统计周期（年月日时），有最近15分钟数据' ,
  `line_id` VARCHAR(100) NULL COMMENT '线路ID' ,
  `line_name` VARCHAR(100) NULL COMMENT '线路名称' ,
  `line_name_new` VARCHAR(200) NULL COMMENT '清洗后的线路名称' ,
  `tower_id` VARCHAR(100) NULL COMMENT '杆塔号' ,
  `pole_name` VARCHAR(100) NULL COMMENT '杆塔名称' ,
  `bs_id` VARCHAR(100) NULL COMMENT '监测终端' ,
  `phase` VARCHAR(100) NULL COMMENT '相位' ,
  `voltage_level` VARCHAR(100) NULL COMMENT '电压等级' ,
  `voltage_level_num` INT NULL COMMENT '电压等级数字' ,
  `ice_ratio` DECIMAL(12,10) NULL COMMENT '覆冰比值' ,
  `rec_ice_speed` DECIMAL(10,2) NULL COMMENT '覆冰速率(mm/h)' ,
  `rec_ice_height` DECIMAL(10,2) NULL COMMENT '覆冰厚度(mm)' ,
  `design_ice_thickness` DECIMAL(10,2) NULL COMMENT '设计冰厚(mm)' ,
  `total_ice_height` DECIMAL(10,2) NULL COMMENT '本轮累计覆冰' ,
  `rec_temperature` DECIMAL(6,2) NULL COMMENT '监测气温(℃)' ,
  `province_code` VARCHAR(100) NULL COMMENT '省份编码' ,
  `province_name` VARCHAR(100) NULL COMMENT '省份' ,
  `bureau_code` VARCHAR(100) NULL COMMENT '地市编码' ,
  `bureau_name` VARCHAR(100) NULL COMMENT '地市' ,
  `area_code` VARCHAR(100) NULL COMMENT '地区编码' ,
  `area_name` VARCHAR(100) NULL COMMENT '地区' ,
  `rec_company_code` VARCHAR(100) NULL COMMENT '所属公司编码' ,
  `rec_company` VARCHAR(100) NULL COMMENT '所属公司' ,
  `vindicate_ocode` VARCHAR(100) NULL COMMENT '运维班组CODE' ,
  `vindicate_oname` VARCHAR(100) NULL COMMENT '运维班组名称' ,
  `vindicate_oid` VARCHAR(100) NULL COMMENT '运维班组ID' ,
  `rec_update_time` DATETIME NULL COMMENT '监测时间' ,
  `create_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '创建时间' ,
  `update_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '更新时间' ,
   PRIMARY KEY (`alert_id`),
  CONSTRAINT `idx_line_name` UNIQUE (`line_name`),
  CONSTRAINT `idx_line_name_new` UNIQUE (`line_name_new`)
)
ENGINE = InnoDB
COMMENT = '覆冰速率告警表';
CREATE INDEX `idx_rec_update_time` 
ON `icing_rate_alarm` (
  `rec_update_time` ASC
);
CREATE INDEX `idx_bureau_code` 
ON `icing_rate_alarm` (
  `bureau_code` ASC
);
CREATE INDEX `idx_icing_rate_alarm_voltage_level_num` 
ON `icing_rate_alarm` (
  `voltage_level_num` ASC
);
CREATE INDEX `idx_monitoring_time` 
ON `icing_rate_alarm` (
  `monitoring_time` ASC
);
CREATE TABLE `line_ice_ratio_alarm` ( 
  `alert_id` VARCHAR(60) NOT NULL COMMENT '告警主键' ,
  `monitoring_time` DATETIME NULL COMMENT '告警监测时间' ,
  `time_code` VARCHAR(100) NULL COMMENT '统计周期（年月日时），有最近15分钟数据' ,
  `line_id` VARCHAR(100) NULL COMMENT '线路ID' ,
  `line_name` VARCHAR(100) NULL COMMENT '线路名称' ,
  `line_name_new` VARCHAR(200) NULL COMMENT '清洗后的线路名称' ,
  `tower_id` VARCHAR(100) NULL COMMENT '杆塔号' ,
  `pole_name` VARCHAR(100) NULL COMMENT '杆塔名称' ,
  `bs_id` VARCHAR(100) NULL COMMENT '监测终端' ,
  `phase` VARCHAR(100) NULL COMMENT '相位' ,
  `rec_update_time` DATETIME NULL COMMENT '监测时间' ,
  `voltage_level` VARCHAR(100) NULL COMMENT '电压等级' ,
  `voltage_level_num` INT NULL COMMENT '电压等级数字' ,
  `ice_threshold` DECIMAL(10,2) NULL COMMENT '融冰启动阈值' ,
  `ice_ratio` DECIMAL(12,10) NULL COMMENT '覆冰比值' ,
  `rec_ice_speed` DECIMAL(10,2) NULL COMMENT '覆冰速率(mm/h)' ,
  `rec_ice_height` DECIMAL(10,2) NULL COMMENT '覆冰厚度(mm)' ,
  `design_ice_thickness` DECIMAL(10,2) NULL COMMENT '设计冰厚(mm)' ,
  `rec_temperature` DECIMAL(6,2) NULL COMMENT '监测气温(℃)' ,
  `three_hour_ice_ratio` DECIMAL(12,10) NULL COMMENT '近3小时覆冰比值' ,
  `three_hour_trend` VARCHAR(100) NULL COMMENT '近3小时覆冰比值趋势（上升/下降）' ,
  `three_hour_trend_value` DECIMAL(12,10) NULL COMMENT '趋势变化数值' ,
  `duration_minutes` INT NULL COMMENT '持续时间（分钟）' ,
  `province_code` VARCHAR(100) NULL COMMENT '省份编码' ,
  `province_name` VARCHAR(100) NULL COMMENT '省份' ,
  `bureau_code` VARCHAR(100) NULL COMMENT '地市编码' ,
  `bureau_name` VARCHAR(100) NULL COMMENT '地市' ,
  `area_code` VARCHAR(100) NULL COMMENT '地区编码' ,
  `area_name` VARCHAR(100) NULL COMMENT '地区' ,
  `rec_company_code` VARCHAR(100) NULL COMMENT '所属公司编码' ,
  `rec_company` VARCHAR(100) NULL COMMENT '所属公司' ,
  `vindicate_ocode` VARCHAR(100) NULL COMMENT '运维班组CODE' ,
  `vindicate_oname` VARCHAR(100) NULL COMMENT '运维班组名称' ,
  `vindicate_oid` VARCHAR(100) NULL COMMENT '运维班组ID' ,
  `handle_status` TINYINT NULL COMMENT '处置状态: 0 未处置 1 已处置' ,
  `deice_process_status` VARCHAR(100) NULL COMMENT '监测融冰处理状态' ,
  `deice_work_content` TEXT NULL COMMENT '监测融冰工作内容' ,
  `handle_time` DATETIME NULL COMMENT '处置时间' ,
  `handle_person` VARCHAR(100) NULL COMMENT '处置人' ,
  `alert_level` VARCHAR(100) NULL COMMENT '告警级别（网级、省级、地市级）' ,
  `first_drop_time` DATETIME NULL COMMENT '首次下降时间' ,
  `continuous_duration_minutes` INT NULL COMMENT '持续下降时间（分钟）' ,
  `create_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '创建时间' ,
  `update_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '更新时间' ,
   PRIMARY KEY (`alert_id`),
  CONSTRAINT `idx_line_name` UNIQUE (`line_name`),
  CONSTRAINT `idx_line_name_new` UNIQUE (`line_name_new`)
)
ENGINE = InnoDB
COMMENT = '输电线路-覆冰比值告警表';
CREATE INDEX `idx_bureau_code` 
ON `line_ice_ratio_alarm` (
  `bureau_code` ASC
);
CREATE INDEX `idx_line_ice_ratio_alarm_voltage_level_num` 
ON `line_ice_ratio_alarm` (
  `voltage_level_num` ASC
);
CREATE INDEX `idx_monitoring_time` 
ON `line_ice_ratio_alarm` (
  `monitoring_time` ASC
);
CREATE INDEX `idx_rec_update_time` 
ON `line_ice_ratio_alarm` (
  `rec_update_time` ASC
);
CREATE TABLE `line_name_aggregation` ( 
  `id` INT AUTO_INCREMENT NOT NULL COMMENT '主键ID' ,
  `line_name_new` VARCHAR(255) NOT NULL COMMENT '线路名称' ,
  `status` VARCHAR(500) NULL COMMENT '状态（标记线路来自哪些表）' ,
  `threshold` DECIMAL(18,2) NULL DEFAULT 0.60  COMMENT '阈值（默认0.6）' ,
  `create_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '创建时间' ,
  `update_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '更新时间' ,
   PRIMARY KEY (`id`),
  CONSTRAINT `idx_line_name_new` UNIQUE (`line_name_new`)
)
ENGINE = InnoDB
COMMENT = '线路名称聚合表';
CREATE INDEX `idx_line_threshold` 
ON `line_name_aggregation` (
  `line_name_new` ASC,
  `threshold` ASC
);
CREATE TABLE `ods_fb_iceinfo` ( 
  `id` VARCHAR(50) NOT NULL COMMENT '主键ID' ,
  `rec_company` VARCHAR(200) NULL COMMENT '分子公司' ,
  `rec_bureau` VARCHAR(200) NULL COMMENT '供电局' ,
  `bureau_code` VARCHAR(200) NULL COMMENT '局编码' ,
  `rec_update_time` DATETIME NULL COMMENT '上报日期' ,
  `rec_linename` VARCHAR(200) NULL COMMENT '线路名称' ,
  `rec_linename_new` VARCHAR(200) NULL COMMENT '清洗后线路名称' ,
  `voltage_level` VARCHAR(200) NULL COMMENT '电压等级' ,
  `voltage_level_num` INT NULL COMMENT '电压等级数字' ,
  `rec_tower_number` VARCHAR(200) NULL COMMENT '杆塔号' ,
  `rec_segement` VARCHAR(200) NULL COMMENT '代表区段' ,
  `rec_weather` VARCHAR(200) NULL COMMENT '天气情况' ,
  `rec_temperature` VARCHAR(200) NULL COMMENT '温度（°C）' ,
  `rec_view_method` VARCHAR(200) NULL COMMENT '观测方法' ,
  `rec_view_time` VARCHAR(200) NULL COMMENT '观冰时间' ,
  `rec_ice_type` VARCHAR(200) NULL COMMENT '覆冰类型' ,
  `rec_ice_position` VARCHAR(200) NULL COMMENT '覆冰位置' ,
  `rec_minwind` VARCHAR(200) NULL COMMENT '覆冰比重（g/cm3）' ,
  `rec_ice_height` VARCHAR(200) NULL COMMENT '标准冰厚（mm）' ,
  `rec_designed_height` VARCHAR(200) NULL COMMENT '设计冰厚（mm）' ,
  `rec_ice_ratio` VARCHAR(200) NULL COMMENT '覆冰比值' ,
  `rec_description` VARCHAR(4000) NULL COMMENT '备注' ,
  `create_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '创建时间' ,
  `update_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '更新时间' ,
   PRIMARY KEY (`id`)
)
ENGINE = InnoDB
COMMENT = '人工观冰记录表';
CREATE INDEX `idx_ods_fb_iceinfo_voltage_level_num` 
ON `ods_fb_iceinfo` (
  `voltage_level_num` ASC
);
CREATE INDEX `idx_rec_bureau` 
ON `ods_fb_iceinfo` (
  `rec_bureau` ASC
);
CREATE INDEX `idx_rec_linename` 
ON `ods_fb_iceinfo` (
  `rec_linename` ASC
);
CREATE INDEX `idx_rec_linename_new` 
ON `ods_fb_iceinfo` (
  `rec_linename_new` ASC
);
CREATE INDEX `idx_rec_update_time` 
ON `ods_fb_iceinfo` (
  `rec_update_time` ASC
);
CREATE TABLE `ods_fb_icemonitorstatusinfo` ( 
  `id` VARCHAR(200) NOT NULL COMMENT '主键ID' ,
  `rec_company` VARCHAR(100) NULL COMMENT '分子公司' ,
  `bureau` VARCHAR(100) NULL COMMENT '运行单位' ,
  `bureau_code` VARCHAR(100) NULL COMMENT '局编码' ,
  `province` VARCHAR(100) NULL COMMENT '省' ,
  `city` VARCHAR(100) NULL COMMENT '市' ,
  `district` VARCHAR(100) NULL COMMENT '区/县' ,
  `fetch` VARCHAR(200) NULL COMMENT '位置' ,
  `admin_code` VARCHAR(20) NULL COMMENT '行政区划编码' ,
  `bs_id` VARCHAR(100) NULL COMMENT '终端编号' ,
  `line_name` VARCHAR(200) NULL COMMENT '站线名称' ,
  `line_name_new` VARCHAR(200) NULL COMMENT '清洗后的线路名称' ,
  `pole_name` VARCHAR(100) NULL COMMENT '安装杆塔号' ,
  `rec_update_time` DATETIME NULL COMMENT '状态日期' ,
  `em_line_name` VARCHAR(200) NULL COMMENT '线路名称(电网管理平台)' ,
  `em_pole_name` VARCHAR(100) NULL COMMENT '安装杆塔(电网管理平台)' ,
  `longitude` DECIMAL(10,6) NULL COMMENT '经度' ,
  `latitude` DECIMAL(10,6) NULL COMMENT '纬度' ,
  `rec_status` VARCHAR(10) NULL COMMENT '是否在线' ,
  `create_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '创建时间' ,
  `update_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '更新时间' ,
   PRIMARY KEY (`id`),
  CONSTRAINT `idx_line_name` UNIQUE (`line_name`),
  CONSTRAINT `idx_line_name_new` UNIQUE (`line_name_new`)
)
ENGINE = InnoDB
COMMENT = '覆冰监测终端运行信息表';
CREATE INDEX `idx_admin_code` 
ON `ods_fb_icemonitorstatusinfo` (
  `admin_code` ASC
);
CREATE INDEX `idx_bs_id` 
ON `ods_fb_icemonitorstatusinfo` (
  `bs_id` ASC
);
CREATE INDEX `idx_bureau` 
ON `ods_fb_icemonitorstatusinfo` (
  `bureau` ASC
);
CREATE INDEX `idx_rec_update_time` 
ON `ods_fb_icemonitorstatusinfo` (
  `rec_update_time` ASC
);
CREATE TABLE `tc_fb_monitor_icedata_last` ( 
  `id` VARCHAR(200) NOT NULL COMMENT '主键ID' ,
  `company` VARCHAR(100) NULL COMMENT '省网公司' ,
  `bureau` VARCHAR(100) NULL COMMENT '地市局' ,
  `bureau_code` VARCHAR(100) NULL COMMENT '局编码' ,
  `line_name` VARCHAR(200) NULL COMMENT '线路名称' ,
  `line_name_new` VARCHAR(200) NULL COMMENT '清洗后的线路名称' ,
  `voltage_level` VARCHAR(64) NULL COMMENT '电压等级' ,
  `voltage_level_num` INT NULL COMMENT '电压等级数字' ,
  `pole_name` VARCHAR(200) NULL COMMENT '杆塔号' ,
  `pole_value` VARCHAR(40) NULL COMMENT '杆塔值' ,
  `bs_id` VARCHAR(200) NULL COMMENT '终端编号' ,
  `phase` VARCHAR(200) NULL COMMENT '监测相位' ,
  `design_ice_thickness` DECIMAL(18,2) NULL COMMENT '设计冰厚(mm)' ,
  `ice_speed` DECIMAL(18,2) NULL COMMENT '覆冰速率(mm/h)' ,
  `ice_height` DECIMAL(18,2) NULL COMMENT '覆冰厚度(mm)' ,
  `ice_rate` DECIMAL(18,10) NULL COMMENT '覆冰比值' ,
  `rebuild_ice_height` DECIMAL(18,2) NULL COMMENT '本轮累计覆冰(mm)' ,
  `rec_qc_ice_height` DECIMAL(18,10) NULL COMMENT '质控冰厚(mm)' ,
  `rec_monitor_time` DATETIME NULL COMMENT '监测时间' ,
  `monitor_temperature` DECIMAL(18,2) NULL COMMENT '监测气温(°C)' ,
  `rec_humidity` DECIMAL(18,2) NULL COMMENT '相对湿度' ,
  `ice_threshold` VARCHAR(100) NULL COMMENT '融冰启动阈值' ,
  `create_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '创建时间' ,
  `update_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '更新时间' ,
   PRIMARY KEY (`id`),
  CONSTRAINT `idx_line_name` UNIQUE (`line_name_new`, `rec_monitor_time`)
)
ENGINE = InnoDB
COMMENT = '覆冰监测表';
CREATE INDEX `idx_bureau_prefix` 
ON `tc_fb_monitor_icedata_last` (
  `bureau_code` ASC,
  `rec_monitor_time` ASC
);
CREATE INDEX `idx_ice_conditions` 
ON `tc_fb_monitor_icedata_last` (
  `rec_monitor_time` ASC,
  `monitor_temperature` ASC,
  `rec_qc_ice_height` ASC,
  `ice_height` ASC,
  `rebuild_ice_height` ASC,
  `ice_rate` ASC,
  `ice_speed` ASC
);
CREATE INDEX `idx_voltage_time` 
ON `tc_fb_monitor_icedata_last` (
  `voltage_level_num` ASC,
  `rec_monitor_time` ASC,
  `bureau_code` ASC
);
CREATE INDEX `idx_pole_name_new` 
ON `tc_fb_monitor_icedata_last` (
  `pole_value` ASC
);
CREATE INDEX `idx_monitor_time_bs_phase` 
ON `tc_fb_monitor_icedata_last` (
  `rec_monitor_time` ASC,
  `bs_id` ASC,
  `phase` ASC,
  `bureau_code` ASC
);
CREATE INDEX `idx_icedata_time_cond` 
ON `tc_fb_monitor_icedata_last` (
  `rec_monitor_time` ASC,
  `monitor_temperature` ASC,
  `rebuild_ice_height` ASC,
  `bs_id` ASC,
  `phase` ASC,
  `line_name` ASC
);
CREATE INDEX `idx_monitor_main` 
ON `tc_fb_monitor_icedata_last` (
  `rec_monitor_time` ASC,
  `voltage_level_num` ASC,
  `monitor_temperature` ASC,
  `rebuild_ice_height` ASC
);
CREATE INDEX `idx_join_conditions` 
ON `tc_fb_monitor_icedata_last` (
  `rec_monitor_time` ASC,
  `bs_id` ASC,
  `phase` ASC,
  `line_name_new` ASC
);
CREATE TABLE `tc_fb_yj_main_tower_h` ( 
  `id` VARCHAR(200) NOT NULL COMMENT '主键ID' ,
  `province_name` VARCHAR(50) NULL COMMENT '省公司' ,
  `bureau_name` VARCHAR(50) NULL COMMENT '地市局' ,
  `bureau_code` VARCHAR(100) NULL COMMENT '局编码' ,
  `line_name` VARCHAR(200) NULL COMMENT '线路名称' ,
  `line_name_new` VARCHAR(200) NULL COMMENT '清洗后的线路名称' ,
  `voltage_level` VARCHAR(64) NULL COMMENT '电压等级' ,
  `voltage_level_num` INT NULL COMMENT '电压等级数字' ,
  `tower_name` VARCHAR(200) NULL COMMENT '杆塔名称' ,
  `pole_value` VARCHAR(40) NULL COMMENT '杆塔值' ,
  `line_id` VARCHAR(100) NULL COMMENT '线路id' ,
  `tower_id` VARCHAR(100) NULL COMMENT '杆塔id' ,
  `warn_ice_height` DECIMAL(18,2) NULL COMMENT '预测覆冰厚度（有气温订正）(mm)' ,
  `ice_ratio` DECIMAL(18,10) NULL COMMENT '预测覆冰比值（有气温订正）' ,
  `pole_ice_height_origin` DECIMAL(18,2) NULL COMMENT '预测覆冰厚度（无气温订正）(mm)' ,
  `ice_ratio_origin` DECIMAL(18,10) NULL COMMENT '预测覆冰比值（无气温订正）' ,
  `ice_ratio_range_desc` VARCHAR(100) NULL COMMENT '覆冰比值区间' ,
  `warn_date` DATETIME NULL COMMENT '预测时间' ,
  `batch_time` DATETIME NULL COMMENT '预测批次时间' ,
  `create_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '创建时间' ,
  `update_time` DATETIME NULL DEFAULT CURRENT_TIMESTAMP  COMMENT '更新时间' ,
   PRIMARY KEY (`id`),
  CONSTRAINT `idx_line_name_new` UNIQUE (`line_name_new`),
  CONSTRAINT `idx_line_name` UNIQUE (`line_name`)
)
ENGINE = InnoDB
COMMENT = '覆冰预测表';
CREATE INDEX `idx_batch_time_warn_date` 
ON `tc_fb_yj_main_tower_h` (
  `batch_time` ASC,
  `warn_date` ASC
);
CREATE INDEX `idx_warn_date_voltage` 
ON `tc_fb_yj_main_tower_h` (
  `warn_date` ASC,
  `voltage_level_num` ASC,
  `bureau_code` ASC
);
CREATE INDEX `idx_warn_date_batch_time` 
ON `tc_fb_yj_main_tower_h` (
  `warn_date` ASC,
  `batch_time` ASC
);
CREATE INDEX `idx_warn_date` 
ON `tc_fb_yj_main_tower_h` (
  `warn_date` ASC
);
CREATE INDEX `idx_tc_fb_yj_main_tower_h_voltage_level_num` 
ON `tc_fb_yj_main_tower_h` (
  `voltage_level_num` ASC
);
CREATE INDEX `idx_order_optimized` 
ON `tc_fb_yj_main_tower_h` (
  `bureau_code` ASC,
  `batch_time` ASC,
  `ice_ratio` DESC,
  `warn_date` ASC
);
CREATE INDEX `idx_order_by` 
ON `tc_fb_yj_main_tower_h` (
  `bureau_code` ASC,
  `ice_ratio` DESC,
  `warn_date` ASC,
  `batch_time` ASC
);
CREATE INDEX `idx_max_batch_query` 
ON `tc_fb_yj_main_tower_h` (
  `bureau_code` ASC,
  `batch_time` DESC
);
CREATE INDEX `idx_main_query` 
ON `tc_fb_yj_main_tower_h` (
  `bureau_code` ASC,
  `warn_date` ASC,
  `batch_time` ASC,
  `ice_ratio` ASC
);
CREATE INDEX `idx_batch_time` 
ON `tc_fb_yj_main_tower_h` (
  `batch_time` ASC
);
CREATE INDEX `idx_dynamic_query` 
ON `tc_fb_yj_main_tower_h` (
  `bureau_code` ASC,
  `batch_time` ASC,
  `warn_date` ASC,
  `ice_ratio` ASC
);
CREATE INDEX `idx_bureau_code_warn_date` 
ON `tc_fb_yj_main_tower_h` (
  `bureau_code` ASC,
  `warn_date` ASC
);
CREATE INDEX `idx_bureau_batch_desc` 
ON `tc_fb_yj_main_tower_h` (
  `bureau_code` ASC,
  `batch_time` DESC
);
