package com.campus.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.campus.entity.SysUser;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Select;
import org.apache.ibatis.annotations.Update;

import java.util.List;
import java.util.Map;

@Mapper
public interface SysUserMapper extends BaseMapper<SysUser> {

    /** SQLite 表结构自检：用于给旧库补 avatar 列 */
    @Select("PRAGMA table_info(sys_user)")
    List<Map<String, Object>> tableInfo();

    @Update("ALTER TABLE sys_user ADD COLUMN avatar TEXT NOT NULL DEFAULT ''")
    int addAvatarColumn();

    @Update("ALTER TABLE sys_user ADD COLUMN gender TEXT NOT NULL DEFAULT ''")
    int addGenderColumn();

    @Update("ALTER TABLE sys_user ADD COLUMN student_no TEXT NOT NULL DEFAULT ''")
    int addStudentNoColumn();

    @Update("ALTER TABLE sys_user ADD COLUMN class_name TEXT NOT NULL DEFAULT ''")
    int addClassNameColumn();
}
