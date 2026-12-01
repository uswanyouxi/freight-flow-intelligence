from zipfile import ZipFile

from freight.transform import clean_cfs, clean_faf


def test_faf_keeps_domestic_interstate_flows_and_preserves_codes(tmp_path):
    zip_path = tmp_path / "FAF6.0_State.zip"
    with ZipFile(zip_path, "w") as archive:
        archive.writestr(
            "FAF6.0_State.csv",
            "dms_origst,dms_destst,sctg2,dms_mode,trade_type,tons_2022,value_2022\n"
            "01,05,01,1,1,12.5,20\n"
            "01,01,01,1,1,30,40\n"
            "01,05,01,2,2,50,60\n",
        )

    result = clean_faf(zip_path)

    assert result.to_dicts() == [
        {
            "year": 2022,
            "origin_fips": "01",
            "destination_fips": "05",
            "sctg2": "01",
            "mode_code": "1",
            "tonnage_thousand_tons": 12.5,
            "value_million_usd_2022": 20.0,
        }
    ]


def test_cfs_applies_measure_flags_independently(tmp_path):
    zip_path = tmp_path / "CF2200A01.zip"
    with ZipFile(zip_path, "w") as archive:
        archive.writestr(
            "CF2200A01.dat",
            "#GEOTYPE|ST|GEO_LABEL|DMODE|DMODE_LABEL|YEAR|TON|TON_F|VAL|VAL_F\n"
            "02|01|Alabama|11|Truck|2022|10||0|S\n"
            "02|01|Alabama|12|Rail|2022|0|S|15|\n"
            "02|01|Alabama|13|Water|2022|0|Z|0|S\n"
            "16|01|Birmingham CFS Area|11|Truck|2022|30||40|\n"
            "02|01|Alabama|11|Truck|2017|50||60|\n",
        )

    result = clean_cfs(zip_path).sort("cfs_mode_code")

    assert result["origin_fips"].to_list() == ["01", "01", "01"]
    assert result["cfs_mode_code"].to_list() == ["11", "12", "13"]
    assert result["tonnage_thousand_tons"].to_list() == [10, None, 0]
    assert result["tonnage_flag"].to_list() == [None, "S", "Z"]
    assert result["value_million_usd"].to_list() == [None, 15, None]
    assert result["value_flag"].to_list() == ["S", None, "S"]
