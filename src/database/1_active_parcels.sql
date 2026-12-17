/* t-SQL */

IF OBJECT_ID(N'dbo.[11_active_parcels]', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.[11_active_parcels] (
        [id] INT IDENTITY(1,1) NOT NULL,
        [createdDate] DATETIME2(3) NOT NULL
            CONSTRAINT [DF_02_active_parcels_createdDate] DEFAULT SYSUTCDATETIME(),
        [updatedDate] DATETIME2(3) NOT NULL
            CONSTRAINT [DF_02_active_parcels_updatedDate] DEFAULT SYSUTCDATETIME(),
        [code] NVARCHAR(50) NOT NULL
            CONSTRAINT [DF_02_active_parcels_code]
            DEFAULT (CONVERT(NVARCHAR(36), NEWID())),

        [user_id] NVARCHAR(50) NOT NULL,
        [exploitation_filename] NVARCHAR(255) NOT NULL,
        [season_year] SMALLINT NOT NULL,
        [province] NVARCHAR(75) NOT NULL,
        [municipality] NVARCHAR(150) NOT NULL,
        [polygon] INT NOT NULL,
        [parcel] INT NOT NULL,

        [parcel_name] NVARCHAR(150) NOT NULL,
        [surface_ha] DECIMAL(12,4) NOT NULL,
        [well] BIT NOT NULL
            CONSTRAINT [DF_02_active_parcels_well] DEFAULT 0,
        [rented] BIT NOT NULL
            CONSTRAINT [DF_02_active_parcels_rented] DEFAULT 0,

        [parcel_geometry] GEOGRAPHY NULL,
        [geometry_updated_at] DATETIME2(3) NULL,

        [plowed] BIT NOT NULL
            CONSTRAINT [DF_02_active_parcels_plowed] DEFAULT 0,
        [fertilizer_1_done] BIT NOT NULL
            CONSTRAINT [DF_02_active_parcels_fertilizer_1_done] DEFAULT 0,
        [fertilizer_1_details] NVARCHAR(MAX) NULL,
        [fertilizer_2_done] BIT NOT NULL
            CONSTRAINT [DF_02_active_parcels_fertilizer_2_done] DEFAULT 0,
        [fertilizer_2_details] NVARCHAR(MAX) NULL,
        [roller_done] BIT NOT NULL
            CONSTRAINT [DF_02_active_parcels_roller_done] DEFAULT 0,
        [phytosanitary_done] BIT NOT NULL
            CONSTRAINT [DF_02_active_parcels_phytosanitary_done] DEFAULT 0,
        [phytosanitary_details] NVARCHAR(MAX) NULL,
        [crop_assigned] BIT NOT NULL
            CONSTRAINT [DF_02_active_parcels_crop_assigned] DEFAULT 0,
        [crop_details] NVARCHAR(MAX) NULL,

        [row_version] ROWVERSION NOT NULL,

        CONSTRAINT [PK_02_active_parcels]
            PRIMARY KEY NONCLUSTERED ([code]),
        CONSTRAINT [CK_02_active_parcels_positive_values]
            CHECK (
                [season_year] > 0
                AND [polygon] > 0
                AND [parcel] > 0
                AND [surface_ha] > 0
            ),
        CONSTRAINT [CK_02_active_parcels_geometry]
            CHECK (
                [parcel_geometry] IS NULL
                OR (
                    [parcel_geometry].STSrid = 4326
                    AND [parcel_geometry].STIsValid() = 1
                )
            )
    );

    CREATE UNIQUE CLUSTERED INDEX [CX_02_active_parcels_id]
        ON dbo.[11_active_parcels] ([id]);

    CREATE UNIQUE NONCLUSTERED INDEX [UX_02_active_parcels_business_key]
        ON dbo.[11_active_parcels] (
            [user_id],
            [exploitation_filename],
            [season_year],
            [province],
            [municipality],
            [polygon],
            [parcel]
        );
END;
GO

IF OBJECT_ID(N'dbo.[02_active_parcels_history]', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.[02_active_parcels_history] (
        [id] INT IDENTITY(1,1) NOT NULL
            CONSTRAINT [PK_02_active_parcels_history] PRIMARY KEY CLUSTERED,
        [createdDate] DATETIME2(3) NOT NULL,
        [updatedDate] DATETIME2(3) NOT NULL,
        [code] NVARCHAR(50) NOT NULL,

        [user_id] NVARCHAR(50) NOT NULL,
        [exploitation_filename] NVARCHAR(255) NOT NULL,
        [season_year] SMALLINT NOT NULL,
        [province] NVARCHAR(75) NOT NULL,
        [municipality] NVARCHAR(150) NOT NULL,
        [polygon] INT NOT NULL,
        [parcel] INT NOT NULL,

        [parcel_name] NVARCHAR(150) NOT NULL,
        [surface_ha] DECIMAL(12,4) NOT NULL,
        [well] BIT NOT NULL,
        [rented] BIT NOT NULL,

        [parcel_geometry] GEOGRAPHY NULL,
        [geometry_updated_at] DATETIME2(3) NULL,

        [plowed] BIT NOT NULL,
        [fertilizer_1_done] BIT NOT NULL,
        [fertilizer_1_details] NVARCHAR(MAX) NULL,
        [fertilizer_2_done] BIT NOT NULL,
        [fertilizer_2_details] NVARCHAR(MAX) NULL,
        [roller_done] BIT NOT NULL,
        [phytosanitary_done] BIT NOT NULL,
        [phytosanitary_details] NVARCHAR(MAX) NULL,
        [crop_assigned] BIT NOT NULL,
        [crop_details] NVARCHAR(MAX) NULL,

        [row_version] BINARY(8) NOT NULL
    );

    CREATE NONCLUSTERED INDEX [IX_02_active_parcels_history_code_updatedDate]
        ON dbo.[02_active_parcels_history] (
            [code],
            [updatedDate] DESC,
            [id] DESC
        );
END;
GO
