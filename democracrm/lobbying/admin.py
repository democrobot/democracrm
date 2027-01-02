from django.contrib import admin


from .models import (
    PoliticalParty, Voter,
    GoverningBody, PoliticalSubdivision, SubdivisionBoundary, PublicOfficial, PublicOfficialPosition, PublicOfficialGroup,
    PublicOffice, LegislativeCommittee, LegislativeCommitteeRole, Legislation, LegislationGroup, LegislativeSession,
    RecordedVote, MemberVote, LegislationTracker, LegislationAction, SupportLevel
)


@admin.register(PoliticalParty)
class PoliticalPartyAdmin(admin.ModelAdmin):
    list_display = ['name', 'parent', 'level', 'abbreviation', 'initial']


@admin.register(Voter)
class VoterAdmin(admin.ModelAdmin):
    list_display = ['full_name', 'id', 'status', 'political_party', 'full_physical_address',
                    'county', 'email_address', 'phone_number']
    readonly_fields = ('uuid',)


@admin.register(GoverningBody)
class GoverningBodyAdmin(admin.ModelAdmin):
    list_display = ['name', 'level']


@admin.register(PublicOffice)
class PublicOfficeAdmin(admin.ModelAdmin):
    list_display = ['name', 'office_type', 'parent', 'governing_body', 'total_seats']


@admin.register(PoliticalSubdivision)
class PoliticalSubdivisionAdmin(admin.ModelAdmin):
    list_display = ['name', 'public_office', 'district', 'seats', 'boundary']
    list_filter = ['public_office', 'boundary',]
    ordering = ['public_office', 'district', 'name']
    search_help_text = 'Search on last public office or boundary'
    #search_fields = ['public_official__last_name', 'political_subdivision__district', 'leadership_title', 'notes']


@admin.register(SubdivisionBoundary)
class SubdivisionBoundaryAdmin(admin.ModelAdmin):
    list_display = ['political_subdivision', 'legislative_session', 'boundary']
    list_filter = ['legislative_session']
    # Boundaries carry large shapes, so look them up by ID instead of listing them
    raw_id_fields = ['political_subdivision', 'boundary']


@admin.register(PublicOfficial)
class PublicOfficialAdmin(admin.ModelAdmin):
    list_display = ['full_name', 'position', 'position__political_subdivision', 'is_elected']
    list_filter = ['position__is_elected', 'position__public_office']
    #ordering = ['person.last_name', 'person.first_name']
    # search_help_text = 'Search on last name, district, leadership title, and notes'
    # search_fields = ['last_name', 'political_subdivision__district', 'leadership_title', 'notes']


@admin.register(PublicOfficialPosition)
class PublicOfficialPositionAdmin(admin.ModelAdmin):
    list_display = ['name', 'public_official', 'public_office', 'is_leadership', 'leadership_title', 'political_subdivision']
    list_filter = ['is_elected', 'is_leadership', 'public_office', 'public_official__political_party']
    #ordering = ['last_name', 'first_name']
    search_help_text = 'Search on last name, district, leadership title, and notes'
    search_fields = ['public_official__last_name', 'political_subdivision__district', 'leadership_title', 'notes']

    @admin.display(description='Political Party')
    def political_party(self, obj):
        if obj.public_official.political_party:
            return obj.public_official.political_party
        else:
            return None


@admin.register(PublicOfficialGroup)
class PublicOfficialGroupAdmin(admin.ModelAdmin):
    list_display = ['name', 'description']


@admin.register(LegislativeCommittee)
class LegislativeCommitteeAdmin(admin.ModelAdmin):
    list_display = ['name', 'public_office']

@admin.register(LegislativeCommitteeRole)
class LegislativeCommitteeRoleAdmin(admin.ModelAdmin):
    list_display = ['public_official', 'type', 'committee']


@admin.register(LegislativeSession)
class LegislativeSessionAdmin(admin.ModelAdmin):
    list_display = ['name', 'public_office', 'short_code', 'start_date', 'end_date']
    ordering = ['-start_date']


@admin.register(Legislation)
class LegislationAdmin(admin.ModelAdmin):
    list_display = ['name', 'public_office', 'legislative_session', 'sponsor', 'url', 'status']


@admin.register(LegislationAction)
class LegislationActionAdmin(admin.ModelAdmin):
    list_display = ['legislation', 'description', 'classification', 'timestamp']


@admin.register(RecordedVote)
class RecordedVoteAdmin(admin.ModelAdmin):
    list_display = ['number', 'public_office', 'legislative_session', 'held_on', 'category', 'question', 'result']
    list_filter = ['public_office', 'legislative_session', 'category']
    search_fields = ['question', 'description']
    raw_id_fields = ['legislation']


@admin.register(MemberVote)
class MemberVoteAdmin(admin.ModelAdmin):
    list_display = ['recorded_vote', 'public_official', 'recorded_name', 'recorded_party', 'position']
    list_filter = ['position']
    list_select_related = ['recorded_vote__public_office', 'public_official__person']
    raw_id_fields = ['recorded_vote', 'public_official']


@admin.register(LegislationGroup)
class LegislationGroupAdmin(admin.ModelAdmin):
    list_display = ['name']

@admin.register(LegislationTracker)
class LegislationTrackerAdmin(admin.ModelAdmin):
    list_display = ['name', 'legislation']

@admin.register(SupportLevel)
class SupportLevelAdmin(admin.ModelAdmin):
    list_display = ['public_official', 'tracker__legislation', 'support',]
    list_filter = ['public_official', 'support', 'public_official__political_party']
    # ordering = ['last_name', 'first_name']
    # search_help_text = 'Search on last name, district, leadership title, and notes'
    search_fields = ['public_official__first_name', 'public_official__last_name', 'notes']
