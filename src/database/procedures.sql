/* t-SQL */

IF OBJECT_ID(N'dbo.sp_insert_row_generic', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_insert_row_generic;
GO

CREATE PROCEDURE dbo.sp_insert_row_generic
    @table_name NVARCHAR(128),
    @column_list NVARCHAR(MAX),
    @value_list NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;

    IF @table_name IS NULL OR LTRIM(RTRIM(@table_name)) = ''
        THROW 50001, 'The table_name parameter is required.', 1;

    DECLARE @sql NVARCHAR(MAX);
    SET @sql = N'
        INSERT INTO ' + QUOTENAME(@table_name) + N' (' + @column_list + N')
        VALUES (' + @value_list + N');';

    EXEC sys.sp_executesql @sql;
END;
GO

IF OBJECT_ID(N'dbo.sp_update_row_generic', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_update_row_generic;
GO

CREATE PROCEDURE dbo.sp_update_row_generic
    @table_name NVARCHAR(128),
    @code NVARCHAR(50),
    @update_assignments NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;

    IF @table_name IS NULL OR LTRIM(RTRIM(@table_name)) = ''
        THROW 50002, 'The table_name parameter is required.', 1;

    IF @code IS NULL OR LTRIM(RTRIM(@code)) = ''
        THROW 50003, 'The code parameter is required.', 1;

    DECLARE @main_table NVARCHAR(128) = QUOTENAME(@table_name);
    DECLARE @history_table NVARCHAR(128) = QUOTENAME(@table_name + '_history');
    DECLARE @history_columns NVARCHAR(MAX);
    DECLARE @snapshot_columns NVARCHAR(MAX);
    DECLARE @code_literal NVARCHAR(100) = '''' + REPLACE(@code, '''', '''''') + '''';
    DECLARE @sql NVARCHAR(MAX);

    SELECT @history_columns = STRING_AGG(QUOTENAME(COLUMN_NAME), ',')
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = @table_name + '_history'
      AND COLUMN_NAME <> 'id'
    GROUP BY TABLE_NAME;

    SELECT @snapshot_columns = STRING_AGG(
        CASE
            WHEN COLUMN_NAME = 'id' THEN NULL
            WHEN COLUMN_NAME = 'updatedDate' THEN 'GETDATE()'
            ELSE QUOTENAME(COLUMN_NAME)
        END,
        ','
    )
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = @table_name
      AND COLUMN_NAME NOT IN ('id', 'createdDate', 'code')
    GROUP BY TABLE_NAME;

    SET @snapshot_columns = N'[' + STUFF((
        SELECT ', ' + CASE
            WHEN c.COLUMN_NAME = 'id' THEN NULL
            WHEN c.COLUMN_NAME = 'updatedDate' THEN 'GETDATE()'
            ELSE QUOTENAME(c.COLUMN_NAME)
        END
        FROM INFORMATION_SCHEMA.COLUMNS c
        WHERE c.TABLE_NAME = @table_name
          AND c.COLUMN_NAME NOT IN ('id', 'createdDate', 'code')
        ORDER BY c.ORDINAL_POSITION
        FOR XML PATH(''), TYPE
    ).value('.', 'NVARCHAR(MAX)'), 1, 2, '') + ']';

    IF @snapshot_columns IS NULL
        SET @snapshot_columns = N'';

    SET @sql = N'
        UPDATE ' + @main_table + N'
        SET ' + @update_assignments + N'
        WHERE [code] = ' + @code_literal + N';

        INSERT INTO ' + @history_table + N' (' + @history_columns + N')
        SELECT ' + @history_columns + N'
        FROM ' + @main_table + N'
        WHERE [code] = ' + @code_literal + N';';

    EXEC sys.sp_executesql @sql;
END;
GO

IF OBJECT_ID(N'dbo.sp_restore_previous_row_generic', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_restore_previous_row_generic;
GO

CREATE PROCEDURE dbo.sp_restore_previous_row_generic
    @table_name NVARCHAR(128),
    @code NVARCHAR(50)
AS
BEGIN
    SET NOCOUNT ON;

    IF @table_name IS NULL OR LTRIM(RTRIM(@table_name)) = ''
        THROW 50004, 'The table_name parameter is required.', 1;

    IF @code IS NULL OR LTRIM(RTRIM(@code)) = ''
        THROW 50005, 'The code parameter is required.', 1;

    DECLARE @main_table NVARCHAR(128) = QUOTENAME(@table_name);
    DECLARE @history_table NVARCHAR(128) = QUOTENAME(@table_name + '_history');
    DECLARE @code_literal NVARCHAR(100) = '''' + REPLACE(@code, '''', '''''') + '''';
    DECLARE @update_columns NVARCHAR(MAX);
    DECLARE @sql NVARCHAR(MAX);

    SELECT @update_columns = STRING_AGG(QUOTENAME(c.COLUMN_NAME) + N' = h.' + QUOTENAME(c.COLUMN_NAME), ', ')
    FROM INFORMATION_SCHEMA.COLUMNS c
    WHERE c.TABLE_NAME = @table_name
      AND c.COLUMN_NAME NOT IN ('id', 'createdDate', 'code')
    GROUP BY c.TABLE_NAME;

    SET @sql = N'
        WITH last_version AS (
            SELECT TOP (1) *
            FROM ' + @history_table + N'
            WHERE [code] = ' + @code_literal + N'
            ORDER BY [updatedDate] DESC, [id] DESC
        )
        UPDATE target
        SET
            ' + @update_columns + N',
            target.[updatedDate] = GETDATE()
        FROM ' + @main_table + N' AS target
        INNER JOIN last_version AS h
            ON target.[code] = h.[code];

        DELETE FROM ' + @history_table + N'
        WHERE [id] IN (
            SELECT TOP (1) [id]
            FROM ' + @history_table + N'
            WHERE [code] = ' + @code_literal + N'
            ORDER BY [updatedDate] DESC, [id] DESC
        );';

    EXEC sys.sp_executesql @sql;
END;
GO

IF OBJECT_ID(N'dbo.sp_archive_active_parcel_version', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_archive_active_parcel_version;
GO

CREATE PROCEDURE dbo.sp_archive_active_parcel_version
    @code NVARCHAR(50)
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO dbo.[02_active_parcels_history] (
        [createdDate],
        [updatedDate],
        [code],
        [user_id],
        [exploitation_filename],
        [season_year],
        [province],
        [municipality],
        [polygon],
        [parcel],
        [parcel_name],
        [surface_ha],
        [well],
        [rented],
        [parcel_geometry],
        [geometry_updated_at],
        [plowed],
        [fertilizer_1_done],
        [fertilizer_1_details],
        [fertilizer_2_done],
        [fertilizer_2_details],
        [roller_done],
        [phytosanitary_done],
        [phytosanitary_details],
        [crop_assigned],
        [crop_details],
        [row_version]
    )
    SELECT
        [createdDate],
        [updatedDate],
        [code],
        [user_id],
        [exploitation_filename],
        [season_year],
        [province],
        [municipality],
        [polygon],
        [parcel],
        [parcel_name],
        [surface_ha],
        [well],
        [rented],
        [parcel_geometry],
        [geometry_updated_at],
        [plowed],
        [fertilizer_1_done],
        [fertilizer_1_details],
        [fertilizer_2_done],
        [fertilizer_2_details],
        [roller_done],
        [phytosanitary_done],
        [phytosanitary_details],
        [crop_assigned],
        [crop_details],
        [row_version]
    FROM dbo.[11_active_parcels]
    WHERE [code] = @code;

    IF @@ROWCOUNT = 0
        THROW 51001, 'Cannot archive a missing active parcel.', 1;
END;
GO

IF OBJECT_ID(N'dbo.sp_sync_active_parcel_from_json', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_sync_active_parcel_from_json;
GO

CREATE PROCEDURE dbo.sp_sync_active_parcel_from_json
    @user_id NVARCHAR(50),
    @exploitation_filename NVARCHAR(255),
    @season_year SMALLINT,
    @province NVARCHAR(75),
    @municipality NVARCHAR(150),
    @polygon INT,
    @parcel INT,
    @parcel_name NVARCHAR(150),
    @surface_ha DECIMAL(12,4),
    @well BIT,
    @rented BIT,
    @crop_assigned BIT,
    @crop_details NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF @user_id IS NULL OR LTRIM(RTRIM(@user_id)) = ''
        THROW 51002, 'The user_id parameter is required.', 1;
    IF @exploitation_filename IS NULL OR LTRIM(RTRIM(@exploitation_filename)) = ''
        THROW 51003, 'The exploitation_filename parameter is required.', 1;
    IF @season_year IS NULL OR @season_year <= 0
        OR @province IS NULL OR LTRIM(RTRIM(@province)) = ''
        OR @municipality IS NULL OR LTRIM(RTRIM(@municipality)) = ''
        OR @polygon IS NULL OR @polygon <= 0
        OR @parcel IS NULL OR @parcel <= 0
        THROW 51004, 'A complete parcel business key is required.', 1;
    IF @parcel_name IS NULL OR LTRIM(RTRIM(@parcel_name)) = ''
        OR @surface_ha IS NULL OR @surface_ha <= 0
        THROW 51005, 'Parcel name and positive surface are required.', 1;
    IF @well IS NULL OR @rented IS NULL OR @crop_assigned IS NULL
        THROW 51006, 'Well, rented and crop-assigned flags are required.', 1;

    DECLARE @code NVARCHAR(50);
    DECLARE @result NVARCHAR(10);

    BEGIN TRY
        BEGIN TRANSACTION;

        SELECT @code = [code]
        FROM dbo.[11_active_parcels] WITH (
            UPDLOCK,
            HOLDLOCK,
            INDEX([UX_02_active_parcels_business_key])
        )
        WHERE [user_id] = @user_id
          AND [exploitation_filename] = @exploitation_filename
          AND [season_year] = @season_year
          AND [province] = @province
          AND [municipality] = @municipality
          AND [polygon] = @polygon
          AND [parcel] = @parcel;

        IF @code IS NULL
        BEGIN
            SET @code = CONVERT(NVARCHAR(36), NEWID());

            INSERT INTO dbo.[11_active_parcels] (
                [code],
                [user_id],
                [exploitation_filename],
                [season_year],
                [province],
                [municipality],
                [polygon],
                [parcel],
                [parcel_name],
                [surface_ha],
                [well],
                [rented],
                [crop_assigned],
                [crop_details]
            )
            VALUES (
                @code,
                @user_id,
                @exploitation_filename,
                @season_year,
                @province,
                @municipality,
                @polygon,
                @parcel,
                @parcel_name,
                @surface_ha,
                @well,
                @rented,
                @crop_assigned,
                @crop_details
            );

            SET @result = N'inserted';
        END
        ELSE IF EXISTS (
            SELECT
                [parcel_name],
                [surface_ha],
                [well],
                [rented],
                [crop_assigned],
                [crop_details]
            FROM dbo.[11_active_parcels]
            WHERE [code] = @code
            EXCEPT
            SELECT
                @parcel_name,
                @surface_ha,
                @well,
                @rented,
                @crop_assigned,
                @crop_details
        )
        BEGIN
            EXEC dbo.sp_archive_active_parcel_version @code = @code;

            UPDATE dbo.[11_active_parcels]
            SET [parcel_name] = @parcel_name,
                [surface_ha] = @surface_ha,
                [well] = @well,
                [rented] = @rented,
                [crop_assigned] = @crop_assigned,
                [crop_details] = @crop_details,
                [updatedDate] = SYSUTCDATETIME()
            WHERE [code] = @code;

            SET @result = N'updated';
        END
        ELSE
        BEGIN
            SET @result = N'unchanged';
        END;

        COMMIT TRANSACTION;

        SELECT
            [code],
            [row_version],
            @result AS [result]
        FROM dbo.[11_active_parcels]
        WHERE [code] = @code;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;
        THROW;
    END CATCH;
END;
GO

IF OBJECT_ID(N'dbo.sp_get_active_parcels', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_get_active_parcels;
GO

CREATE PROCEDURE dbo.sp_get_active_parcels
    @user_id NVARCHAR(50),
    @exploitation_filename NVARCHAR(255),
    @season_year SMALLINT
AS
BEGIN
    SET NOCOUNT ON;

    IF @user_id IS NULL OR LTRIM(RTRIM(@user_id)) = ''
        THROW 51007, 'The user_id parameter is required.', 1;
    IF @exploitation_filename IS NULL OR LTRIM(RTRIM(@exploitation_filename)) = ''
        THROW 51008, 'The exploitation_filename parameter is required.', 1;
    IF @season_year IS NULL OR @season_year <= 0
        THROW 51009, 'A positive season_year is required.', 1;

    SELECT
        [id],
        [createdDate],
        [updatedDate],
        [code],
        [user_id],
        [exploitation_filename],
        [season_year],
        [province],
        [municipality],
        [polygon],
        [parcel],
        [parcel_name],
        [surface_ha],
        [well],
        [rented],
        [parcel_geometry].STAsText() AS [geometry_wkt],
        [parcel_geometry].STSrid AS [geometry_srid],
        [geometry_updated_at],
        [plowed],
        [fertilizer_1_done],
        [fertilizer_1_details],
        [fertilizer_2_done],
        [fertilizer_2_details],
        [roller_done],
        [phytosanitary_done],
        [phytosanitary_details],
        [crop_assigned],
        [crop_details],
        [row_version]
    FROM dbo.[11_active_parcels]
    WHERE [user_id] = @user_id
      AND [exploitation_filename] = @exploitation_filename
      AND [season_year] = @season_year
    ORDER BY [province], [municipality], [polygon], [parcel];
END;
GO

IF OBJECT_ID(N'dbo.sp_refresh_active_parcel_geometry', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_refresh_active_parcel_geometry;
GO

CREATE PROCEDURE dbo.sp_refresh_active_parcel_geometry
    @user_id NVARCHAR(50),
    @code NVARCHAR(50),
    @geometry_wkt NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF @user_id IS NULL OR LTRIM(RTRIM(@user_id)) = ''
        THROW 51010, 'The user_id parameter is required.', 1;
    IF @code IS NULL OR LTRIM(RTRIM(@code)) = ''
        THROW 51011, 'The code parameter is required.', 1;
    IF @geometry_wkt IS NULL OR LTRIM(RTRIM(@geometry_wkt)) = ''
        THROW 51012, 'The geometry_wkt parameter is required.', 1;

    DECLARE @new_geometry GEOGRAPHY =
        GEOGRAPHY::STGeomFromText(@geometry_wkt, 4326);
    DECLARE @current_geometry GEOGRAPHY;

    IF @new_geometry.STIsValid() <> 1
        THROW 51013, 'The supplied parcel geometry is invalid.', 1;

    BEGIN TRY
        BEGIN TRANSACTION;

        SELECT @current_geometry = [parcel_geometry]
        FROM dbo.[11_active_parcels] WITH (UPDLOCK, HOLDLOCK)
        WHERE [code] = @code
          AND [user_id] = @user_id;

        IF @@ROWCOUNT = 0
            THROW 51014, 'The active parcel was not found for this user.', 1;

        IF @current_geometry IS NULL
           OR @current_geometry.STEquals(@new_geometry) <> 1
            EXEC dbo.sp_archive_active_parcel_version @code = @code;

        UPDATE dbo.[11_active_parcels]
        SET [parcel_geometry] = @new_geometry,
            [geometry_updated_at] = SYSUTCDATETIME(),
            [updatedDate] = SYSUTCDATETIME()
        WHERE [code] = @code
          AND [user_id] = @user_id;

        COMMIT TRANSACTION;

        SELECT
            [code],
            [geometry_updated_at],
            [row_version]
        FROM dbo.[11_active_parcels]
        WHERE [code] = @code
          AND [user_id] = @user_id;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;
        THROW;
    END CATCH;
END;
GO

IF OBJECT_ID(N'dbo.sp_update_active_parcel_work_state', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_update_active_parcel_work_state;
GO

CREATE PROCEDURE dbo.sp_update_active_parcel_work_state
    @user_id NVARCHAR(50),
    @code NVARCHAR(50),
    @expected_row_version BINARY(8),
    @plowed BIT,
    @fertilizer_1_done BIT,
    @fertilizer_1_details NVARCHAR(MAX),
    @fertilizer_2_done BIT,
    @fertilizer_2_details NVARCHAR(MAX),
    @roller_done BIT,
    @phytosanitary_done BIT,
    @phytosanitary_details NVARCHAR(MAX),
    @crop_assigned BIT,
    @crop_details NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF @user_id IS NULL OR LTRIM(RTRIM(@user_id)) = ''
        THROW 51015, 'The user_id parameter is required.', 1;
    IF @code IS NULL OR LTRIM(RTRIM(@code)) = ''
        THROW 51016, 'The code parameter is required.', 1;
    IF @expected_row_version IS NULL
        THROW 51017, 'The expected_row_version parameter is required.', 1;
    IF @plowed IS NULL OR @fertilizer_1_done IS NULL
        OR @fertilizer_2_done IS NULL OR @roller_done IS NULL
        OR @phytosanitary_done IS NULL OR @crop_assigned IS NULL
        THROW 51018, 'All work-state flags are required.', 1;

    DECLARE @current_row_version BINARY(8);

    BEGIN TRY
        BEGIN TRANSACTION;

        SELECT @current_row_version = [row_version]
        FROM dbo.[11_active_parcels] WITH (UPDLOCK, HOLDLOCK)
        WHERE [code] = @code
          AND [user_id] = @user_id;

        IF @current_row_version IS NULL
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT N'not_found' AS [result], CAST(NULL AS BINARY(8)) AS [row_version];
            RETURN;
        END;

        IF @current_row_version <> @expected_row_version
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT N'conflict' AS [result], @current_row_version AS [row_version];
            RETURN;
        END;

        IF NOT EXISTS (
            SELECT
                [plowed],
                [fertilizer_1_done],
                [fertilizer_1_details],
                [fertilizer_2_done],
                [fertilizer_2_details],
                [roller_done],
                [phytosanitary_done],
                [phytosanitary_details],
                [crop_assigned],
                [crop_details]
            FROM dbo.[11_active_parcels]
            WHERE [code] = @code
            EXCEPT
            SELECT
                @plowed,
                @fertilizer_1_done,
                @fertilizer_1_details,
                @fertilizer_2_done,
                @fertilizer_2_details,
                @roller_done,
                @phytosanitary_done,
                @phytosanitary_details,
                @crop_assigned,
                @crop_details
        )
        BEGIN
            COMMIT TRANSACTION;
            SELECT N'unchanged' AS [result], @current_row_version AS [row_version];
            RETURN;
        END;

        EXEC dbo.sp_archive_active_parcel_version @code = @code;

        UPDATE dbo.[11_active_parcels]
        SET [plowed] = @plowed,
            [fertilizer_1_done] = @fertilizer_1_done,
            [fertilizer_1_details] = @fertilizer_1_details,
            [fertilizer_2_done] = @fertilizer_2_done,
            [fertilizer_2_details] = @fertilizer_2_details,
            [roller_done] = @roller_done,
            [phytosanitary_done] = @phytosanitary_done,
            [phytosanitary_details] = @phytosanitary_details,
            [crop_assigned] = @crop_assigned,
            [crop_details] = @crop_details,
            [updatedDate] = SYSUTCDATETIME()
        WHERE [code] = @code
          AND [user_id] = @user_id
          AND [row_version] = @expected_row_version;

        IF @@ROWCOUNT = 0
            THROW 51019, 'The active parcel changed during the update.', 1;

        COMMIT TRANSACTION;

        SELECT
            N'updated' AS [result],
            [row_version]
        FROM dbo.[11_active_parcels]
        WHERE [code] = @code
          AND [user_id] = @user_id;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;
        THROW;
    END CATCH;
END;
GO
