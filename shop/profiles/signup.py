"""Optional account names; authentication identifiers remain unchanged."""
from django import forms


class CustomerSignupNames(forms.Form):
    first_name = forms.CharField(label='First and middle names', max_length=150, required=False,
                                 widget=forms.TextInput(attrs={'autocomplete': 'given-name'}))
    last_name = forms.CharField(label='Surname', max_length=150, required=False,
                                widget=forms.TextInput(attrs={'autocomplete': 'family-name'}))

    def signup(self, request, user):
        user.first_name = self.cleaned_data.get('first_name', '')
        user.last_name = self.cleaned_data.get('last_name', '')
        user.save(update_fields=['first_name', 'last_name'])
